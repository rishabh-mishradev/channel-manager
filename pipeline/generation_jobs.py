"""Generation jobs — app queue ke 'queued' item asal pipeline se chalao.

Nightly (nightly_run.py) state se generation_status == 'queued' wale
item uthata hai aur yahan bhejta hai:
  kind song   -> Kaggle primary; Kaggle fail ho toh explicitly
                 configured HF Spaces backup. Har route ke audio par
                 wahi sakht QA/vocal/alignment/video gates chalte hain.
                 Lyrics job mein na hon toh blocked — purana gaana
                 chup-chaap dobara nahi gayega. Ek raat mein ek hi
                 gaana (ACE_SONGS_PER_NIGHT, ZeroGPU quota).
  kind image  -> gen_images router, SIRF photo-quality route
                 (sirf Cloudflare — painting wale Pollinations/OVH
                 draft route yahan kabhi nahi, Rishabh ka niyam)
  kind thumbnail -> FLUX (sirf Cloudflare, 1280x720) background +
                 thumbnail_engine Pillow text A/B/C variant. FLUX bg
                 Snap/FrameWala par (FrameWala AI photo par asal edit
                 filter, 16 Dec 11:45; RamTech par asal screenshot
                 ya labeled concept demo, AI daava nahi).
  kind reel/video (default) -> reel_factory.render_with_meta
                 (andar gen_images per-line photo + quality gate)

Jo asal mein nahi chal sakta (key nahi, quota, quality gate fail,
kind samajh nahi aaya) uska status 'blocked' + saaf wajah — jhootha
'done' kabhi nahi. Done matlab file asal mein bani aur size > 0 hai.

Auto-post: posting_plans() READY/APPROVED post ke liye posting.py
chalata hai — dono taale (POSTING_ENABLED + POSTING_NOT_BEFORE)
posting.py ke andar hi hain; taala band ho toh dry-run payload,
network bilkul nahi. Taale khule hon tab bhi media bytes runner par
na hon toh post nahi, 'blocked' wajah milegi.

Runners inject ho sakte hain (tests ke liye) — default asal module.
"""
import datetime
import copy as _copy
import hashlib
import json
import math
import os
import re
import sys
import tempfile
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import supabase_sync

_KIND_ALIASES = {
    "song": "song", "gaana": "song", "audio": "song", "ace": "song",
    "image": "image", "photo": "image", "tasveer": "image",
    "thumbnail": "thumbnail", "thumb": "thumbnail",
    "reel": "reel", "video": "reel", "short": "reel",
    "song_reel": "reel", "song_video": "reel", "gaana_video": "reel",
    # backend d: FFmpeg/Whisper/Remotion template asal queue se
    "template": "template", "before_after": "template",
    "caption": "template", "word_caption": "template",
    "hook_card": "template", "ken_burns": "template",
    "remotion": "template",
    # Cycle53 apply (16 Dec): photo post asal runner se
    "photo_post": "photo_post", "photo-post": "photo_post",
    # Rishabh 19 Dec: Agnes direct-video lane kahin-kahin
    "agnes_video": "agnes_video", "direct_video": "agnes_video",
    "ai_video": "agnes_video",
}
_CHANNEL_KIND = {"snap": "shayari", "ramtech": "ramtech",
                 "editing": "editing"}
_REEL_KINDS = ("song", "shayari", "bakchodi", "ramtech", "editing")

# batch22 pair4 (MERCURY-GENERATION-JOBS-HARDENING-15DEC): extra override
# se asal status/file/bytes kabhi nahi badlenge. _song_wait mein file/
# artifact asal QA-review raasta hai (caller deta hai), isliye wahan sirf
# status/error/media_url/song_wait_status protected hain.
_DONE_PROTECTED_KEYS = frozenset({
    "generation_status", "generation_error", "media_url", "file",
    "artifact", "bytes", "song_wait_status"})
_WAIT_PROTECTED_KEYS = frozenset({
    "generation_status", "generation_error", "media_url",
    "song_wait_status"})
_CONTROL_CHARS = frozenset(chr(c) for c in range(0x00, 0x20)) | \
    frozenset(chr(c) for c in range(0x7F, 0xA0))
_BIDI_CHARS = frozenset(
    "\u200e\u200f\u202a\u202b\u202c\u202d\u202e"
    "\u2066\u2067\u2068\u2069\u061c")
_ZERO_WIDTH_REMOVE_CHARS = frozenset("\u200b\u200c\u2060\ufeff")
# ZWJ (U+200D) jaan-bujh kar nahi hataya — Devanagari conjunct barkarar.


def _strip_control(text):
    """Bidi/zero-width/control/lone-surrogate saaf; ZWJ+Hindi barkarar.
    Tab shabd jod na de, isliye space banta hai."""
    if not isinstance(text, str):
        return text
    return "".join(
        " " if ch == "\t" else ch for ch in text
        if ch == "\t" or (ch not in _CONTROL_CHARS
                           and ch not in _BIDI_CHARS
                           and ch not in _ZERO_WIDTH_REMOVE_CHARS
                           and not (0xD800 <= ord(ch) <= 0xDFFF)))


def _safe_extra(extra, protected):
    if not isinstance(extra, dict):
        return None
    out = {k: v for k, v in extra.items()
           if isinstance(k, str) and k not in protected}
    return out or None


def _is_positive_int_or_none(limit):
    return limit is None or (isinstance(limit, int)
                             and not isinstance(limit, bool)
                             and limit > 0)


def job_kind(item):
    if not isinstance(item, dict):
        return None                      # ajnabee item — blocked hoga
    raw = str(item.get("generation_kind") or item.get("kind")
              or item.get("type") or "").strip().lower()
    if raw in _KIND_ALIASES:
        return _KIND_ALIASES[raw]
    if raw:
        return None                      # ajnabee kind — blocked hoga
    text = " ".join(str(item.get(k) or "") for k in
                    ("title", "topic", "script")).lower()
    if "gaana" in text or "lyrics" in text or "song" in text:
        return "song"
    return "reel"


def _lines(item, limit=6):
    """Sirf list/str lines; malformed item/field ya invalid limit par
    fail-closed [] (apply note: ValueError nahi, asal signature
    _lines(item, limit=6) barkarar). limit=None = poori lyrics,
    positive int = cap. Bidi/control saaf, ZWJ barkarar."""
    if not isinstance(item, dict) or not _is_positive_int_or_none(limit):
        return []
    raw = (item.get("lines") or item.get("lyrics")
           or item.get("lyric_line") or item.get("lyrics_lines")
           or item.get("script") or "")
    # Guarantee3: canonical wala hi section niyam — poori
    # bracket line ([Verse 1]/[Chorus x2]) header hai, sung
    # line nahi. Exact-naam wali soochi [Verse 1] ko lyric
    # bana kar vocal/alignment mein missing ginati thi.
    def _is_section(y):
        return len(y) >= 2 and y.startswith("[") and y.endswith("]")
    if isinstance(raw, list):
        lines = [y for x in raw if isinstance(x, str)
                 for y in (_strip_control(x).strip(),)
                 if y and not _is_section(y)]
    elif isinstance(raw, str):
        lines = [y for ln in raw.splitlines() if ln.strip()
                 for y in (_strip_control(ln.strip(" -*#")).strip(),)
                 if y and not _is_section(y)]
    else:
        return []
    return lines if limit is None else lines[:limit]


# A8: wajah-class ek jagah, structured reason_code ke saath.
# Text-marker ("quota" shabd kahin bhi) wait nahi banayega — asal
# 429 / quota-exceeded / rate-limit sandesh hi wait hai. Galat
# marker (caption mein quota shabd, "quota sabit nahi") blocked.
_QUOTA_WAIT_RE = re.compile(
    r"((http|error|status|code)\D{0,3}429\b|429\b.{0,20}(too many|quota|rate|limit)|quota\s+(khatm|exceeded|exhausted|full|over)"
    r"|rate\s*limit|too many requests|neurons?\s+(khatm|exceeded)"
    r"|resource[_ ]exhausted|zero\s*gpu|gpu\s+(unavailable|limit)"
    r"|payment required|\b402\b)", re.I)
_NEGATED_QUOTA_RE = re.compile(
    r"(quota|429)[^.]{0,40}(nahi|not|no\b|sabit nahi)"
    r"|(nahi|not)[^.]{0,20}(quota|429)", re.I)


def classify_reason(text, status=""):
    """(reason_code, is_wait) — har park/block ki ek kasauti."""
    t = str(text or "")
    low = t.lower()
    st = str(status or "").upper()
    # 1 Jan 2027 (run97): vision route dead hone par error mein gemini
    # 429 ka "quota" text bhi aata tha — pehle QUOTA_WAIT label lag
    # jata tha aur asal wajah (vision producer fail) chhup jati thi.
    # Specific marker pehle: vision dead = VISION_DEAD, wait nahi.
    if ("vision model mara" in low or "vision_route_dead" in low
            or "koi vision route verdict nahi" in low
            or "koi live vision route nahi" in low):
        return "VISION_DEAD", False
    if st == "WAITING_FOR_FREE_QUOTA" or (
            _QUOTA_WAIT_RE.search(t)
            and not _NEGATED_QUOTA_RE.search(t)):
        return "QUOTA_WAIT", True
    if st == "WAITING_FOR_FREE_GPU" or "still running" in low \
            or "poll budget" in low:
        return "GPU_WAIT", True
    if st in ("WAITING_FOR_LYRICS", "WAITING_FOR_VOCAL_REVIEW",
              "WAITING_FOR_LYRIC_ALIGNMENT",
              "WAITING_FOR_MEDIA_REVIEW"):
        return st, True
    # Run #81 P0-2/P0-3: asal wajah-code — dead model, dead vision,
    # intra-reel duplicate alag dikhein, 'photo nahi mili' mein na ghulein.
    if "intra-reel duplicate" in low:
        return "INTRA_REEL_DUPLICATE", False
    if ("vision model mara" in low or "vision_route_dead" in low
            or "koi live vision route nahi" in low):
        return "VISION_DEAD", False
    if ("lane band" in low or "dead model" in low
            or ("models-list" in low and "missing" in low)
            or ("live models-list" in low and "missing" in low)):
        return "MODEL_DEAD", False
    if "banned style" in low or "banned prompt" in low:
        return "BANNED_PROMPT", False
    if "duplicate" in low or "repeat" in low or "novelty" in low:
        return "NOVELTY_BLOCK", False
    if any(m in low for m in _CODE_BUG_MARKERS):
        return "CODE_BUG", False
    if "credential" in low or "unauthorized" in low \
            or "401" in low or "403" in low or "key nahi" in low:
        return "CREDENTIAL", False
    if "upload" in low:
        return "UPLOAD_FAIL", False
    if st.startswith("WAITING"):
        return st, True
    return "BLOCKED", False


def _blocked(wajah, reason_code=None):
    code, _w = classify_reason(wajah)
    return {"generation_status": "blocked", "generation_error": wajah,
            "media_url": "", "reason_code": reason_code or code}


def _waiting(status, wajah, reason_code=None):
    # Quota khatm = WAIT state persist hogi, blocked/done nahi;
    # agla nightly dobara uthayega, paid fallback kabhi nahi.
    # A46: plain "waiting" persist nahi hoga — asal wajah-status.
    if str(status).strip().lower() == "waiting":
        status = "WAITING_FOR_MEDIA_REVIEW"
    code, _w = classify_reason(wajah, status)
    return {"generation_status": status, "generation_error": wajah,
            "media_url": "", "reason_code": reason_code or code}


def _phase5_status(new_status, env):
    """Naye Phase5 status schema migration (Rishabh SQL kadam) ke baad
    hi generation_status mein; tab tak purana safe status, asal naam
    song_wait_status field mein."""
    # A46: schema WAITING_FOR_* maanta hai — plain waiting sirf
    # explicit PHASE5_NEW_STATUSES=false par (purana DB).
    if not (isinstance(env, dict) and str(
            env.get("PHASE5_NEW_STATUSES") or "").strip().lower()
            == "false"):
        return new_status
    if not isinstance(new_status, str):
        return new_status
    return {"WAITING_FOR_LYRICS": "waiting",
            "WAITING_FOR_VOCAL_REVIEW": "waiting",
            "WAITING_FOR_LYRIC_ALIGNMENT": "waiting",
            "QA_FAILED": "blocked"}.get(new_status, new_status)


def _song_wait(new_status, wajah, env, extra=None):
    out = _waiting(_phase5_status(new_status, env), wajah)
    out["song_wait_status"] = new_status
    safe = _safe_extra(extra, _WAIT_PROTECTED_KEYS)
    if safe:
        out.update(safe)
    return out


def _done(path, artifact, extra=None):
    if not isinstance(path, str) or not path or not os.path.isfile(path):
        return _blocked(f"file bani hi nahi / khaali hai: {path}")
    try:
        size = os.path.getsize(path)
    except OSError:
        return _blocked(f"file read nahi hui: {path}")
    if size == 0:
        return _blocked(f"file bani hi nahi / khaali hai: {path}")
    out = {"generation_status": "done", "generation_error": "",
           "media_url": "", "file": path, "artifact": artifact,
           "bytes": size}
    safe = _safe_extra(extra, _DONE_PROTECTED_KEYS)
    if safe:
        out.update(safe)
    return out


def _with_snap_plan(out, job):
    """Blocked/waiting return par snap_plan saath bhejo (copy,
    asal dict mutate NAHI — draft sudhaar)."""
    if not isinstance(out, dict):
        return out
    plan = job.get("snap_plan") if isinstance(job, dict) else None
    # Guarantee3-route: provider_calls ginati blocked/waiting
    # return par bhi bache — ledger wahi padhega.
    _pc = job.get("provider_calls") if isinstance(job, dict) else None
    if not isinstance(plan, dict) and not isinstance(_pc, dict):
        return out
    copied = dict(out)
    if isinstance(plan, dict):
        copied["snap_plan"] = dict(plan)
    if isinstance(_pc, dict) \
            and not isinstance(copied.get("provider_calls"), dict):
        copied["provider_calls"] = dict(_pc)
    return copied


def _snap_wait_response(e, job):
    """WP2d: SnapPhotoUnavailable -> WAITING_FOR_FREE_QUOTA.
    Photo quota/route mile tab agla nightly wahi plan uthayega;
    drawn/hero fallback kabhi nahi."""
    missing = getattr(e, "missing", []) or []
    reasons = getattr(e, "reasons", []) or []
    wajah = ("snap per-line asal photo nahi mili (line "
             + ", ".join(str(x) for x in missing)
             + ") — photo quota/route ka intezaar, drawn/hero "
               "fallback band")
    if reasons:
        # Run #81 P0-3: har atki line ki asal wajah poori (pehle 400
        # char par kat jaati thi — 'line2: generation fa' jaisa).
        wajah += ": " + "; ".join(str(r) for r in reasons)[:2000]
    # Run #79: har missing photo ko WAITING_FOR_FREE_QUOTA kehna band.
    # Sirf asal quota/429/route-limit sandesh wait hai; banned-prompt,
    # dup, config ya code error blocked hai saaf wajah ke saath.
    # Guarantee3: vocal pass ke baad photo wait/blocked par
    # jeeta seed gum ho jata tha — agla run wahi gaana dobara
    # banata tha. Winner + attempt log har return par bachega
    # (persist parat result se hi padhti hai).
    _winner = job.get("song_winner") if isinstance(job, dict) else None
    _alog = job.get("song_attempt_log") if isinstance(job, dict) else None
    _quota_like = bool(getattr(e, "quota_like", False))
    if not _quota_like:
        out = _blocked(
            "snap per-line asal photo nahi mili (line "
            + ", ".join(str(x) for x in missing)
            + ") — quota sabit nahi, blocked: " + wajah[:2000])
        out["missing_photo_lines"] = list(missing)
        out["quota_like"] = False
        if isinstance(_winner, dict):
            out["song_winner"] = _winner
        if isinstance(_alog, list):
            out["song_attempt_log"] = _alog
        # Run #81 P0-3: per-line photo_manifest (status/reason_code)
        # gate tak jaye taaki 'photo nahi mili' ki jagah asal wajah dikhe.
        out["photo_manifest"] = list(job.get("photo_manifest") or [])
        return _with_snap_plan(out, job)
    out = _waiting("WAITING_FOR_FREE_QUOTA", wajah)
    out["missing_photo_lines"] = list(missing)
    out["quota_like"] = True
    if isinstance(_winner, dict):
        out["song_winner"] = _winner
    if isinstance(_alog, list):
        out["song_attempt_log"] = _alog
    out["photo_manifest"] = list(job.get("photo_manifest") or [])
    return _with_snap_plan(out, job)


def _song_package_regen_plan(pkg_reasons, photo_report, photo_manifest,
                             attempt, max_regen=2):
    """Package gate fail par usi run wajah-sudhaar regen ka plan.

    Guarantee-B item 6 (run #89: near-duplicate photo + derivative
    verify fail par gaana QA_FAILED mein atak gaya, usi run mein
    sudhaar ka koi raasta nahi tha). Plan sirf tab banta hai jab
    fail asal mein photo se hai aur regen use sudhaar sakta hai:
    - photo_report ke occurrence problems wali line hi regen hogi
      (near-dup jodi mein baad wali line, pehli wali bachegi);
    - fail photo ki sha256 + dHash exclusion mein jayegi, taaki
      wahi/near-duplicate photo dobara qabool na ho
      (reel_factory._photo_excluded);
    - quota fail par plan nahi (quota jalana band), vocal/
      alignment/acceptance/mp3 wajah par bhi nahi (photo regen
      unhe sudhaarta nahi);
    - hadd max_regen baar, uske baad purana QA_FAILED raasta.
    Return None ya {regen_line_ids, feedback, exclude_sha256,
    exclude_dhash, wajah}.
    """
    if not isinstance(attempt, int) or isinstance(attempt, bool) \
            or attempt >= max_regen:
        return None
    if not isinstance(photo_report, dict):
        return None
    if photo_report.get("status") == "WAITING_FOR_FREE_QUOTA":
        return None
    joined = " ".join(str(r) for r in (pkg_reasons or [])).lower()
    # Guarantee2-B: acceptance/loudness wajah photo regen ko
    # nahi rokegi (kaali photo acceptance black bhi deti hai;
    # re-render usi loop mein hoga). Vocal/alignment/mp3 asal
    # alag jad hai — wahan photo quota jalana band barkarar.
    if any(k in joined for k in ("vocal", "alignment", "mp3")):
        return None
    occurrences = photo_report.get("occurrences")
    if not isinstance(occurrences, list) or not occurrences:
        return None
    occ_by_id = {}
    for occ in occurrences:
        if isinstance(occ, dict) and isinstance(
                occ.get("line_id"), int) \
                and not isinstance(occ.get("line_id"), bool):
            occ_by_id[occ["line_id"]] = occ
    manifest_by_id = {}
    if isinstance(photo_manifest, list):
        for entry in photo_manifest:
            if isinstance(entry, dict) and isinstance(
                    entry.get("line_id"), int) \
                    and not isinstance(entry.get("line_id"), bool):
                manifest_by_id[entry["line_id"]] = entry
    regen_ids, feedback = set(), {}
    exclude_sha, exclude_dhash = set(), set()

    def _exclude(line_id):
        entry = manifest_by_id.get(line_id) or {}
        sha = entry.get("sha256")
        if isinstance(sha, str) and len(sha) == 64:
            exclude_sha.add(sha.lower())
        avg = (occ_by_id.get(line_id) or {}).get("avg_hash")
        if isinstance(avg, int) and not isinstance(avg, bool) \
                and 0 <= avg < (1 << 64):
            exclude_dhash.add("%016x" % avg)

    for occ in occurrences:
        if not isinstance(occ, dict):
            continue
        problems = [str(x) for x in (occ.get("problems") or []) if x]
        if not problems:
            continue
        if any("quota" in x.lower() for x in problems):
            return None
        line_id = occ.get("line_id")
        if not isinstance(line_id, int) or isinstance(line_id, bool):
            continue
        near = occ.get("near_dup")
        handled_near = False
        if isinstance(near, list):
            for pair in near:
                if not isinstance(pair, dict):
                    continue
                other = pair.get("other_line_id")
                if not isinstance(other, int) \
                        or isinstance(other, bool):
                    continue
                handled_near = True
                later = max(line_id, other)
                regen_ids.add(later)
                feedback[later] = (
                    "near-duplicate photo: pichhli photo se bilkul "
                    "alag scene, composition aur background rakho")
                _exclude(later)
                _exclude(other)
        other_problems = [x for x in problems
                          if "near-duplicate" not in x]
        if other_problems or not handled_near:
            regen_ids.add(line_id)
            feedback[line_id] = "; ".join(problems)[:400]
            _exclude(line_id)
    if not regen_ids:
        return None
    return {
        "regen_line_ids": sorted(regen_ids),
        "feedback": feedback,
        "exclude_sha256": sorted(exclude_sha),
        "exclude_dhash": sorted(exclude_dhash),
        "wajah": ("package gate photo fail line "
                  + ",".join(str(i + 1) for i in sorted(regen_ids))
                  + " — usi run wajah-sudhaar regen, fail photo "
                    "exclusion ke saath"),
    }


def _song_package_rerender_plan(pkg_reasons, attempt, max_rerender=1):
    """Derivative/acceptance render-wajah par usi run re-render.

    Guarantee2-B: teaser/long/MP3 banne ke baad derivative verify
    ya acceptance (probe/loudness/black/duration/sha) gire toh
    seedha QA_FAILED tha — sudhaar loop tha hi nahi. Render-fixable
    wajah par ek baar saral raaste se dobara render (photo cached,
    quota nahi jalega). Vocal/alignment/photo/mp3/quota wajah par
    plan nahi — woh jad re-render se nahi sudhregi, galat cheez
    ab bhi QA_FAILED par rukegi."""
    if not isinstance(attempt, int) or isinstance(attempt, bool) \
            or attempt >= max_rerender:
        return None
    joined = " ".join(str(r) for r in (pkg_reasons or [])).lower()
    if not joined.strip():
        return None
    if any(k in joined for k in ("vocal", "alignment", "photo gate",
                                 "photo manifest", "mp3", "quota")):
        return None
    if any(k in joined for k in (
            "derivative verify", "acceptance", "probe", "loudness",
            "black video", "duration", "sha256 mismatch",
            "luma", "silent", "wrong dimensions",
            "missing audio stream")):
        return {"wajah": ("package gate render-wajah — usi run "
                           "saral raaste se re-render: "
                           + joined[:300])}
    return None


def _song_verify_inputs(voc):
    """Song gate ko sirf verified vocal/alignment do (Run #79).

    Pehle `_voc.get("alignment") or {"status": "ALIGNED"}` aur
    `vocal_report or {"status": "VOCAL_OK"}` jhoote default the —
    adhoora _voc bhi pass dikhta tha. Ab caller ka koi bhi
    default ALIGNED/VOCAL_OK nahi; verified na ho toh saaf problem.
    """
    voc = voc if isinstance(voc, dict) else {}
    al = voc.get("alignment")
    vr = voc.get("vocal_report")
    problems = []
    try:
        from song_permanent import vocal_report_accepted as _vra
    except Exception:
        _vra = lambda r: isinstance(r, dict) and r.get("status") == "VOCAL_OK"
    if voc.get("vocal_verified") is not True or not _vra(vr):
        problems.append("vocal verified nahi (VOCAL_OK ya poora deterministic saboot + vocal_verified True chahiye)")
    if (voc.get("lyric_alignment_verified") is not True
            or not isinstance(al, dict) or al.get("status") != "ALIGNED"):
        problems.append("lyric alignment verified nahi (ALIGNED + lyric_alignment_verified True chahiye)")
    return al, vr, problems


def _asr_infra_wait_label(error_text):
    """ASR error infra wait hai ya gaane ki galti? (28 Dec
    guarantee chunk A) Groq 401/403 (key/permission/account rok),
    429/quota, aur empty-words (ASR ne shabd hi nahi diye) gaane
    ki koshish nahi jalayenge — WAITING_FOR_FREE_QUOTA infra wait,
    buffer ka 7-din owner-review anant chakkar rokega. Asal galat
    transcript (shabd aaye, score kam) yahan nahi aata."""
    low = str(error_text or "").lower()
    if not low:
        return None
    if "http 401" in low or "groq_api_key" in low:
        return "Groq 401/key rok"
    if "http 403" in low:
        return "Groq 403 permission/account rok"
    if any(s in low for s in (
            "http 429", "429", "quota", "rate limit",
            "too many requests", "daily limit", "exceeded",
            "din cap")):
        return "Groq quota/rate limit"
    if any(s in low for s in (
            "shabd-timing nahi di", "shabd nahi diye",
            "ne shabd nahi", "empty words", "words khaali")):
        return "ASR empty-words"
    # Guarantee2-A: ASR error = transcript saboot hi nahi aaya —
    # 5xx/timeout/network/malformed response gaane ki galti nahi
    # hai. Pehle ye WAITING_FOR_VOCAL_REVIEW ban kar attempt
    # jala deta tha; sahi gaana infra par koshish kho deta tha.
    # Shabd aaye hon aur score kam ho toh woh yahan nahi aata —
    # woh asal vocal verdict hai, attempt jalega.
    if any(s in low for s in (
            "http 500", "http 502", "http 503", "http 504",
            "timed out", "timeout", "urlerror", "connection",
            "temporarily unavailable", "service unavailable",
            "groq whisper fail", "local whisper fail",
            "installed nahi", "response galat", "invalid json",
            "text aur words ka milan nahi", "transcribe crash",
            "non-dict", "budget paar", "budget khatm",
            "halki copy nahi bani", "audio file nahi mili",
            "symlink nahi", "model naam invalid",
            "whisper_model", "galat format mein hai")):
        return "ASR infra/malformed response"
    return None


def _verify_song_vocals(audio_path, lines, env, audio_report=None):
    """Ek hi vocal jaanch: song_vocal_quality.validate_song_vocals
    (audio_report pass, double inspect nahi) + asal word timestamps
    par song_lyric_alignment. VOCAL_OK + ALIGNED tabhi dono verified;
    uncertain WAITING_FOR_VOCAL_REVIEW, alignment adhoora
    WAITING_FOR_LYRIC_ALIGNMENT, silent/tone REJECT -> QA_FAILED."""
    fail = {"voice": False, "vocal_verified": False,
            "lyric_alignment_verified": False}
    captured = {}

    # Lyrics script se Whisper language: Devanagari -> hi, roman
    # Hinglish -> en (roman transcript hi lyric-match se milega;
    # auto-detect Devanagari de de toh sahi gaana bhi fail hota hai).
    _env = dict(env) if isinstance(env, dict) else {}
    if not _env.get("WHISPER_LANGUAGE"):
        _joined = " ".join(str(x) for x in (lines or []))
        _env["WHISPER_LANGUAGE"] = (
            "hi" if any("\u0900" <= c <= "\u097f" for c in _joined)
            else "en")
    _env.pop("WHISPER_PROMPT", None)
    _transcription_requests = 0
    _transcription_request_limit = 3
    # Output-pipe jaanch: teen request har ek ko poora budget
    # milta tha (3 x 600s) — deadline guard ke bawjud ASR
    # step-kill kha sakta tha. Ab ek kul budget, har request ko
    # sirf bacha samay.
    import time as _time_asr
    try:
        _asr_budget_s = max(10.0, float(
            _env.get("WHISPER_TOTAL_BUDGET_S") or 600))
    except (TypeError, ValueError):
        _asr_budget_s = 600.0
    _asr_deadline = _time_asr.monotonic() + _asr_budget_s

    def _request_transcription(path, request_env):
        nonlocal _transcription_requests
        tr = {"error": "transcription attempt budget exhausted"}
        for _attempt in (1, 2):
            if _transcription_requests >= _transcription_request_limit:
                break
            _remaining = _asr_deadline - _time_asr.monotonic()
            if _remaining < 5:
                tr = {"error": "Whisper kul budget paar — "
                               "transcription deadline ke andar "
                               "nahi samaati"}
                break
            _transcription_requests += 1
            _req_env = dict(request_env) \
                if isinstance(request_env, dict) else {}
            _req_env["WHISPER_TOTAL_BUDGET_S"] = str(_remaining)
            try:
                import whisper_captions
                tr = whisper_captions.transcribe_words(path, env=_req_env)
            except Exception as e:
                tr = {"error": f"transcribe crash: {e}"[:300]}
            if not isinstance(tr, dict):
                tr = {"error": "non-dict"}
            _err = str(tr.get("error") or "")
            # Transient (quota pal-bhar/5xx/timeout) par ek retry;
            # shared three-request cap ke andar hi retry.
            if _attempt == 1 and \
                    _transcription_requests < _transcription_request_limit \
                    and any(s in _err for s in (
                    "HTTP 429", "HTTP 500", "HTTP 502", "HTTP 503",
                    "HTTP 504", "timed out", "Timeout", "URLError")):
                continue
            break
        return tr

    def _transcriber(path):
        # Pehla transcript bina prompt saboot hai. Guarantee2-A:
        # alt-language sirf score<0.85 par nahi — score pass par
        # bhi missing-line/extra-gate fail ho toh dusra transcript
        # sahi gaana bacha sakta hai, aur primary error (auth/
        # quota chhod kar) par bhi alt try hoga. Chunav gate-clean
        # rank se hai: saaf transcript (score>=0.85, missing nahi,
        # extra pass) zyada score wale gande transcript se jeetega.
        tr = _request_transcription(path, _env)
        best_env = _env
        _words = tr.get("words") if isinstance(tr, dict) else None

        def _match(words):
            try:
                from song_vocal_quality import _lyric_match as _lm
                return _lm(list(lines), words)
            except Exception:
                return {}

        def _rank(match):
            if not isinstance(match, dict):
                return (0, -1.0, -999)
            _s = match.get("score")
            _s = float(_s) if isinstance(_s, (int, float)) \
                and not isinstance(_s, bool) else -1.0
            _miss = match.get("missing_lines")
            _miss_n = len(_miss) if isinstance(_miss, list) else 999
            _clean = 1 if (_s >= 0.85 and _miss_n == 0
                           and match.get("extra_gate_pass")
                           is not False) else 0
            return (_clean, _s, -_miss_n)

        _primary_match = _match(_words) \
            if isinstance(_words, list) and lines else {}
        _score = _primary_match.get("score") \
            if isinstance(_primary_match, dict) else None
        if lines:
            captured["lyric_score_unprompted"] = _score
            alt_language = (
                "hi" if not any("\u0900" <= c <= "\u097f"
                                for c in " ".join(str(x) for x in lines))
                else "en")
            _primary_error = str(tr.get("error") or "") \
                if isinstance(tr, dict) else ""
            _auth_quota = _asr_infra_wait_label(_primary_error) in (
                "Groq 401/key rok",
                "Groq 403 permission/account rok",
                "Groq quota/rate limit")
            _need_alt = (
                best_env.get("WHISPER_LANGUAGE") != alt_language
                and ((_primary_error and not _auth_quota)
                     or (isinstance(_words, list)
                         and _rank(_primary_match)[0] == 0)))
            if _need_alt:
                alt_env = dict(best_env)
                alt_env["WHISPER_LANGUAGE"] = alt_language
                alt_env.pop("WHISPER_PROMPT", None)
                alt_result = _request_transcription(path, alt_env)
                alt_words = alt_result.get("words") \
                    if isinstance(alt_result, dict) else None
                if isinstance(alt_result, dict) \
                        and alt_result.get("error"):
                    captured["alt_language_error"] = str(
                        alt_result["error"])[:300]
                elif isinstance(alt_words, list) and not alt_words:
                    captured["alt_language_error"] = (
                        "alt-language ASR empty-words")
                if isinstance(alt_words, list) and alt_words:
                    captured["alt_transcript_words"] = len(alt_words)
                    _alt_match = _match(alt_words)
                    alt_score = _alt_match.get("score") \
                        if isinstance(_alt_match, dict) else None
                    captured["lyric_score_alternate_language"] = alt_score
                    if _rank(_alt_match) > _rank(_primary_match):
                        tr, _words, _score, best_env = (
                            alt_result, alt_words, alt_score, alt_env)
                        captured.pop("alt_language_error", None)
            # Run #79 jad: WHISPER_PROMPT expected lyrics bhej kar
            # ASR se wahi shabd wapas bulwata tha — gate ka score
            # KABHI prompted nahi hoga, sirf bina-prompt (primary
            # ya alternate language) transcript saboot hai.
            if isinstance(_words, list):
                captured["transcript_words"] = len(_words)
                captured["transcript_snippet"] = " ".join(
                    str(w.get("word") or "") for w in _words[:24])[:320]
            captured.setdefault(
                "whisper_language", best_env.get("WHISPER_LANGUAGE"))
        captured.update(tr)
        return tr

    try:
        from song_vocal_quality import validate_song_vocals
        vocal = validate_song_vocals(
            audio_path, expected_lines=list(lines or []),
            transcriber=_transcriber, audio_report=audio_report)
    except Exception as e:
        return {**fail, "status": "QA_FAILED",
                "reason": f"vocal jaanch crash: {e}"[:300]}
    if not isinstance(vocal, dict):
        return {**fail, "status": "QA_FAILED", "reason": "vocal non-dict"}
    # C10: whisper route summary mein — kaunsa raasta/model chala,
    # local tiny/base fallback laga ya nahi, ye vocal_report aur
    # _compact_vocal_qa (nightly summary) dono mein saaf dikhe.
    # Pehle captured route kahin stamp hi nahi hota tha.
    vocal = dict(vocal)
    for _k in ("route", "model", "fallback_model", "cache"):
        _v = captured.get(_k)
        if isinstance(_v, str) and _v:
            vocal["whisper_" + _k] = _v[:80]
    if captured.get("local_fallback") is True:
        vocal["whisper_local_fallback"] = True
    for _k, _kk in (("transcript_snippet", "whisper_transcript_snippet"),
                    ("transcript_words", "whisper_transcript_words"),
                    ("whisper_language", "whisper_language")):
        _v = captured.get(_k)
        if isinstance(_v, str) and _v:
            vocal[_kk] = _v[:340]
        elif isinstance(_v, int) and not isinstance(_v, bool):
            vocal[_kk] = _v
    vstatus = vocal.get("status")
    reasons = "; ".join(str(r) for r in vocal.get("reasons") or [])
    # ASR imaandaari (run #87 jad): local base/small Whisper fallback
    # Hindi gayaki par bakwaas transcript deta hai — woh gate ka
    # saboot nahi. Quota/route wait, vocal fail nahi; attempt bhi
    # nahi jalega.
    _asr_local = (captured.get("local_fallback") is True
                  or captured.get("route") == "faster-whisper-local"
                  or vocal.get("whisper_local_fallback") is True)
    # 28 Dec guarantee chunk A: Groq 401/403/empty-words aur
    # alt-language quota bhi infra wait hai, attempt nahi jalega.
    # Alt error primary score se alag jaancha jata hai — alt
    # transcript pass kara sakta tha, uske bina faisla adhura hai.
    _asr_infra = (
        _asr_infra_wait_label(captured.get("error"))
        or _asr_infra_wait_label(captured.get("alt_language_error"))
        or ("ASR empty-words"
            if captured.get("words") == []
            and not captured.get("alt_transcript_words") else None))
    if captured.get("alt_language_error"):
        vocal["asr_alt_language_error"] = str(
            captured["alt_language_error"])[:300]
    if _asr_infra:
        vocal["asr_infra_wait"] = _asr_infra
    _v_reasons_low = " ".join(
        str(x) for x in (vocal.get("reasons") or [])).lower()
    _audio_reject = (vstatus == "REJECT" and any(
        s in _v_reasons_low for s in (
            "silent", "no voiced frames", "pure tone", "test tone",
            "insufficient singing")))
    if (_asr_local or _asr_infra) and not _audio_reject:
        _infra_wajah = _asr_infra or "local Whisper fallback"
        _alt_wajah = (" | alt-language error: "
                      + str(captured["alt_language_error"])[:200]
                      if captured.get("alt_language_error") else "")
        return {"voice": False, "vocal_verified": False,
                "lyric_alignment_verified": False,
                "status": "WAITING_FOR_FREE_QUOTA",
                "vocal_report": vocal,
                "asr_local_fallback": _asr_local,
                "asr_infra_wait": _infra_wajah,
                "reason_code": "QUOTA_WAIT",
                "reason": (f"ASR infra wait ({_infra_wajah}) — "
                           "gaane ki koshish nahi jali, local base "
                           "transcript gate ke liye istemal nahi "
                           "hoga: " + reasons + _alt_wajah)[:700]}
    if vstatus == "REJECT":
        return {**fail, "status": "QA_FAILED", "vocal_report": vocal,
                "reason": reasons or "vocal reject"}
    if vstatus != "VOCAL_OK":
        # Transcript ka tukda wajah mein — agli baar jad andhere
        # mein na dhundhni pade (khaali/bakwaas/Devanagari saaf
        # dikhega). Gaane ke apne shabd hain, personal nahi.
        _snip = captured.get("transcript_snippet")
        _lm = (vocal.get("lyric_match") or {}) \
            if isinstance(vocal.get("lyric_match"), dict) else {}
        _scores = "/".join(
            f"{k}={captured[k]:.2f}" for k in
            ("lyric_score_unprompted",
             "lyric_score_alternate_language")
            if isinstance(captured.get(k), (int, float)))
        if _snip:
            reasons = (f"transcript[{captured.get('whisper_language')},"
                       f"{captured.get('transcript_words')} shabd"
                       + (f", {_scores}" if _scores else "")
                       + f"]: {_snip} | " + reasons)
        if _lm.get("score") is not None:
            reasons = (reasons + f" | lyric_score={_lm['score']:.2f} "
                       f"matched={_lm.get('matched_words')}/"
                       f"{_lm.get('expected_words')} "
                       f"confidence={vocal.get('singing_confidence')}")[:1400]
        # Permanent ilaaj: vocal fail par bhi alignment lautaao —
        # per-line repair ko gayab line ke padosi timing chahiye.
        # Alignment fail hona yahan faisla nahi badalta (status
        # wahi WAITING), sirf repair ka saboot hai.
        _fail_alignment = None
        _fail_words = captured.get("words")
        _fail_dur = None
        if isinstance(audio_report, dict):
            _fail_dur = audio_report.get("duration_seconds")
        if not isinstance(_fail_dur, (int, float)) \
                or isinstance(_fail_dur, bool):
            try:
                from media_probe import probe_audio
                _probe = probe_audio(audio_path)
                _fail_dur = (_probe.get("duration")
                             if isinstance(_probe, dict) else None)
            except Exception:
                _fail_dur = None
        if isinstance(_fail_words, list) and _fail_words \
                and isinstance(_fail_dur, (int, float)):
            try:
                from song_lyric_alignment import (
                    align_reference_lyrics)
                _fail_alignment = align_reference_lyrics(
                    list(lines or []), _fail_words,
                    float(_fail_dur))
            except Exception:
                _fail_alignment = None
        return {**fail, "status": "WAITING_FOR_VOCAL_REVIEW",
                "vocal_report": vocal,
                "alignment": _fail_alignment,
                "reason": reasons or "vocal review baaki hai"}
    # C13: report isi audio se bandha — sha stamp, doosre gaane ki
    # report is par verify nahi hogi.
    try:
        import hashlib as _hl13
        _h = _hl13.sha256()
        with open(audio_path, "rb") as _fh:
            for _chunk in iter(lambda: _fh.read(1 << 20), b""):
                _h.update(_chunk)
        vocal = dict(vocal); vocal["audio_sha256"] = _h.hexdigest()
        _audio_sha13 = _h.hexdigest()
    except Exception:
        # Stamp na lage toh verified bolna jhooth hoga — derivative
        # gate baad mein bandha-nahi bolkar QA_FAILED karega.
        # Yahi fail-closed, asal wajah ke saath.
        return {**fail, "status": "QA_FAILED",
                "vocal_report": vocal,
                "reason": "audio sha256 stamp fail — report bandha "
                          "nahi, verified nahi mana jayega"}
    words = captured.get("words")
    duration = None
    if isinstance(audio_report, dict):
        duration = audio_report.get("duration_seconds")
    if not isinstance(duration, (int, float)) or isinstance(duration, bool):
        try:
            from media_probe import probe_audio
            probe = probe_audio(audio_path)
            duration = probe.get("duration") if isinstance(probe, dict) else None
        except Exception:
            duration = None
    alignment = None
    if isinstance(words, list) and words and isinstance(duration, (int, float)):
        try:
            from song_lyric_alignment import align_reference_lyrics
            alignment = align_reference_lyrics(list(lines or []), words,
                                               float(duration))
            if isinstance(alignment, dict) and _audio_sha13:
                alignment = dict(alignment)
                alignment["audio_sha256"] = _audio_sha13
        except Exception as e:
            alignment = {"status": "WAITING_FOR_LYRIC_ALIGNMENT",
                         "problems": [str(e)[:200]]}
    if not isinstance(alignment, dict) or alignment.get("status") != "ALIGNED":
        probs = []
        if isinstance(alignment, dict):
            probs = [str(x) for x in alignment.get("problems") or []]
        return {"voice": True, "vocal_verified": True,
                "lyric_alignment_verified": False,
                "status": "WAITING_FOR_LYRIC_ALIGNMENT",
                "vocal_report": vocal, "alignment": alignment,
                "reason": "; ".join(probs) or
                "lyric alignment asal timestamps par pass nahi"}
    return {"voice": True, "vocal_verified": True,
            "lyric_alignment_verified": True, "status": "VOCAL_OK",
            "vocal_report": vocal, "alignment": alignment, "reason": ""}


def _make_mp3_derivative(audio_path, out_dir, job_id):
    """WAV master se asal MP3 derivative (Approval mein bajne ke
    liye). Pehle MP3 banta hi nahi tha — sirf WAV+MP4, isliye
    Approval mein MP3 kabhi dikha hi nahi (17 Dec jad).
    -> {file, artifact, sha256, bytes, duration_sec, probe} ya
    {error: wajah}. Fail-closed: nakli MP3 saboot nahi.

    Guarantee3: loudnorm raasta encode par hi nahi, probe/
    duration/stream jaanch par bhi gire toh plain encode se
    ek sudhaar koshish hogi — pehle probe/duration fail par
    seedha QA_FAILED tha aur jeeta hua gaana poora dobara
    banta tha, MP3 ki chhoti wajah par. Dono raaste girein
    toh dono wajah error mein rahengi, nakli MP3 nahi."""
    import hashlib as _hl
    import re as _re2
    import subprocess as _sp
    if not isinstance(audio_path, str) or not os.path.isfile(audio_path):
        return {"error": "MP3 ke liye audio master nahi mila"}
    safe = _re2.sub(r"[^A-Za-z0-9._-]", "-", str(job_id or "song"))[:80]
    mp3_path = os.path.join(out_dir, f"{safe}-gaana.mp3")
    try:
        os.makedirs(out_dir, exist_ok=True)
    except Exception as e:
        return {"error": f"MP3 encode fail: {type(e).__name__}"}

    def _attempt(af, loudnorm_ok):
        """Ek encode+probe koshish -> result dict ya error str."""
        try:
            _sp.run(["ffmpeg", "-y", "-v", "error", "-i", audio_path,
                     "-vn", "-af", af,
                     "-codec:a", "libmp3lame", "-b:a", "192k",
                     "-ar", "44100", "-map_metadata", "-1", mp3_path + ".tmp.mp3"],
                    check=True, capture_output=True, timeout=300)
        except Exception as e:
            return f"MP3 encode fail: {type(e).__name__}"
        if not os.path.isfile(mp3_path + ".tmp.mp3") \
                or os.path.getsize(mp3_path + ".tmp.mp3") == 0:
            return "MP3 file bani nahi/khaali hai"
        try:
            out = _sp.run(["ffprobe", "-v", "error", "-show_entries",
                           "stream=codec_type,codec_name",
                           "-show_entries", "format=duration",
                           "-of", "json", mp3_path + ".tmp.mp3"],
                          check=True, capture_output=True, text=True,
                          timeout=60)
            info = json.loads(out.stdout or "{}")
            streams = info.get("streams") or []
            if not any(isinstance(x, dict)
                       and x.get("codec_type") == "audio"
                       for x in streams):
                return "MP3 mein audio stream nahi hai"
            duration = float((info.get("format") or {}).get("duration"))
            if not (duration > 0):
                return "MP3 duration sahi nahi hai"
            _src = _sp.run(["ffprobe", "-v", "error", "-show_entries",
                            "format=duration", "-of", "json",
                            audio_path],
                           check=True, capture_output=True, text=True,
                           timeout=60)
            _src_dur = float((json.loads(_src.stdout or "{}")
                              .get("format") or {}).get("duration"))
            if _src_dur > 0 and abs(duration - _src_dur) > \
                    max(2.0, _src_dur * 0.05):
                return (f"MP3 duration master se nahi mili "
                        f"({duration:.1f}s vs {_src_dur:.1f}s)")
        except Exception as e:
            return f"MP3 probe fail: {type(e).__name__}"
        h = _hl.sha256()
        with open(mp3_path + ".tmp.mp3", "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        _src_h = _hl.sha256()
        with open(audio_path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                _src_h.update(chunk)
        os.replace(mp3_path + ".tmp.mp3", mp3_path)
        return {"file": mp3_path,
                "source_audio_sha256": _src_h.hexdigest(),
                "artifact": os.path.basename(mp3_path),
                "kind": "song_mp3", "platform": "approval",
                "sha256": h.hexdigest(),
                "bytes": os.path.getsize(mp3_path),
                "duration_sec": round(duration, 3),
                "loudnorm_applied": loudnorm_ok,
                "probe": {"ok": True, "codec": "mp3"}}

    # 27 Dec: wahi loudnorm chain jo video par lagti hai.
    _res = _attempt(
        "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100,"
        "alimiter=limit=0.89", True)
    if isinstance(_res, dict):
        return _res
    _plain = _attempt("aresample=44100,alimiter=limit=0.89", False)
    if isinstance(_plain, dict):
        return _plain
    return {"error": f"{_res} | plain retry bhi fail: {_plain}"}

def _compact_vocal_qa(report, alignment=None):
    """Keep enough bounded vocal evidence in nightly summaries to diagnose waits."""
    if not isinstance(report, dict):
        return None

    compact = {"status": str(report.get("status") or "")[:40]}
    reasons = report.get("reasons")
    if isinstance(reasons, list):
        compact["reasons"] = [
            str(reason)[:240] for reason in reasons[:4]
            if isinstance(reason, str) and reason.strip()
        ]
    confidence = report.get("singing_confidence")
    if (isinstance(confidence, (int, float))
            and not isinstance(confidence, bool)
            and math.isfinite(confidence)):
        compact["singing_confidence"] = round(confidence, 4)

    match = report.get("lyric_match")
    if isinstance(match, dict):
        compact_match = {}
        score = match.get("score")
        if (isinstance(score, (int, float))
                and not isinstance(score, bool) and math.isfinite(score)):
            compact_match["score"] = round(score, 4)
        for key in ("matched_words", "expected_words", "extra_words"):
            value = match.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                compact_match[key] = max(0, value)
        if isinstance(match.get("extra_ratio"), (int, float)) \
                and not isinstance(match.get("extra_ratio"), bool):
            compact_match["extra_ratio"] = round(
                match["extra_ratio"], 4)
        missing = match.get("missing_lines")
        if isinstance(missing, list):
            compact_match["missing_lines"] = [
                str(line)[:120] for line in missing[:4]
                if isinstance(line, str)
            ]
        line_matches = match.get("line_matches")
        if isinstance(line_matches, list):
            compact_match["line_matches"] = [
                {
                    "line": str(line.get("line") or "")[:120],
                    "matched_words": line.get("matched_words"),
                    "expected_words": line.get("expected_words"),
                }
                # Guarantee2-A: 8-line gaane ki aakhiri linein
                # summary se gum thi (sirf pehli 4) — 12 tak rakho.
                for line in line_matches[:12]
                if isinstance(line, dict)
                and isinstance(line.get("matched_words"), int)
                and not isinstance(line.get("matched_words"), bool)
                and isinstance(line.get("expected_words"), int)
                and not isinstance(line.get("expected_words"), bool)
            ]
        compact["lyric_match"] = compact_match

    # C10: whisper route summary mein barkarar (bounded, sirf naam)
    for key in ("whisper_route", "whisper_model",
                "whisper_fallback_model", "whisper_cache"):
        value = report.get(key)
        if isinstance(value, str) and value:
            compact[key] = value[:80]
    if report.get("whisper_local_fallback") is True:
        compact["whisper_local_fallback"] = True
    for key in ("whisper_language", "whisper_transcript_snippet"):
        value = report.get(key)
        if isinstance(value, str) and value:
            compact[key] = value[:200]
    if isinstance(report.get("whisper_transcript_words"), int) \
            and not isinstance(report.get("whisper_transcript_words"), bool):
        compact["whisper_transcript_words"] = report["whisper_transcript_words"]
    if isinstance(alignment, dict):
        compact["alignment_status"] = str(alignment.get("status") or "")[:40]
        _aprobs = alignment.get("problems")
        if isinstance(_aprobs, list) and _aprobs:
            compact["alignment_problems"] = [
                str(x)[:160] for x in _aprobs[:4] if x]
    if report.get("asr_infra_wait"):
        compact["asr_infra_wait"] = str(
            report["asr_infra_wait"])[:80]
    if report.get("asr_alt_language_error"):
        compact["asr_alt_language_error"] = str(
            report["asr_alt_language_error"])[:200]
    return compact


# ---------------- asal runners (default) ----------------

def _ace_fallback(payload, out_dir, env):
    # ace_kaggle folder pipeline ke andar hai — path jod kar import.
    import sys as _sys
    _dir = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "ace_kaggle")
    if _dir not in _sys.path:
        _sys.path.insert(0, _dir)
    import ace_spaces
    # Guarantee2-A: QA-fail retry agle Space par jayega — order
    # payload ke _fallback_order se, sirf jaane-pehchane naam.
    _order = payload.get("_fallback_order") \
        if isinstance(payload, dict) else None
    if isinstance(_order, list) and _order and all(
            isinstance(x, str) and x in ace_spaces.SPACES
            for x in _order):
        return ace_spaces.submit_with_fallback(
            payload, out_dir, order=list(_order), env=env)
    return ace_spaces.submit_with_fallback(payload, out_dir, env=env)


# Tests inhe badal kar bina network/quota poora raasta jaanchte hain.
# C17: official-HF branch dead thi (caller 0, route blocked) —
# sirf asal fallback submitter bacha.
ACE_SUBMITTERS = {"fallback": _ace_fallback}


_CODE_BUG_MARKERS = (
    "is not defined", "has no attribute", "unexpected keyword",
    "positional argument", "list index out of range",
    "division by zero", "unsupported operand", "not callable",
    "cannot import", "no module named", "nameerror", "typeerror",
    "attributeerror", "importerror", "modulenotfounderror",
    "keyerror", "indexerror", "syntaxerror", "indentationerror",
    "zerodivisionerror", "recursionerror", "assertionerror",
    "unboundlocalerror", "valueerror: invalid literal",
)
_FRAMEWALA_WAIT_MARKERS = (
    "network band hai", "draft route", "ai photo bhi nahi bani",
    "quota", "429", "neuron", "rate limit", "photo route fail",
    "timed out", "timeout", "connection", "temporarily unavailable",
    "service unavailable", "502", "503", "504",
)


def _framewala_photo_wait(exc, job):
    """FrameWala asal/AI photo na mile toh nakli before/after kabhi
    nahi — WAITING_FOR_FREE_QUOTA, agla nightly retry (ChatGPT
    Generation Fix). Doosri crash blocked hi rahegi.

    Run #72 jad: har "FrameWala render blocked" ko quota wait maan
    liya jata tha, isliye _line_force NameError bhi
    WAITING_FOR_FREE_QUOTA label ke peeche chhup gaya. Ab code-bug
    nishan mile toh blocked asal wajah ke saath; quota wait sirf
    jaane-pehchane photo/quota/route sandesh par; anjaan sandesh
    bhi blocked (fail-closed, quota ka jhootha label nahi)."""
    msg = str(exc)[:400]
    if "FrameWala render blocked" not in msg:
        return None
    low = msg.lower()
    if any(marker in low for marker in _CODE_BUG_MARKERS):
        return _with_snap_plan(_blocked(
            msg + " — ye code bug hai, photo quota nahi; "
                  "fix ke bina retry bekaar hai"), job)
    if classify_reason(msg)[1] or any(
            marker in low for marker in (
                "network band hai", "draft route",
                "ai photo bhi nahi bani", "photo route fail",
                "timed out", "timeout", "connection",
                "temporarily unavailable", "service unavailable",
                "502", "503", "504")):
        out = _waiting(
            "WAITING_FOR_FREE_QUOTA",
            msg + " — asal photo ka intezaar, nakli before/after band")
        return _with_snap_plan(out, job)
    return _with_snap_plan(_blocked(
        msg + " — wajah quota/route sabit nahi, isliye quota wait "
              "nahi; asal wajah upar hai"), job)


def _quota_error(text):
    # A8: substring nahi, ek classifier
    return classify_reason(text)[0] == "QUOTA_WAIT"


def _kaggle_job_id(item):
    """Kaggle load_jobs id regex [A-Za-z0-9_-]{1,64} hai — item id
    mein space/dot ho toh notebook push ke BAAD fail hota tha.
    Push se pehle wahi shape bana do."""
    raw = str(item.get("id") or "ace-song") if isinstance(
        item, dict) else "ace-song"
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", raw).strip("_-")[:50]
    return safe or "ace-song"


def _batch_seeds(payload, best_of=6):
    """Best-of-N seed ek hi formula se (Kaggle job + jobs.json
    artifact dono) — artifact pehle single-seed tha, haath se
    chalane par best-of-6 gayab ho jata tha."""
    import song_factory as _sf_bs
    base = payload.get("seed")
    if not isinstance(base, int) or isinstance(base, bool):
        base = 0
    seeds = [base]
    bi = 1
    while len(seeds) < max(1, min(8, best_of)):
        bs = _sf_bs.deterministic_seed(
            payload.get("lyrics"), payload.get("style"),
            payload.get("bpm"), payload.get("duration"),
            "bestof", str(base), str(bi))
        bi += 1
        if bs not in seeds:
            seeds.append(bs)
    return seeds


def _kaggle_jobs_file(item, payload, out_dir):
    """HF quota/route fail ho toh Kaggle ke liye taiyaar jobs.json
    artifact mein rakho (ace_kaggle/load_jobs wala shape). Kaggle par
    notebook chalana ab bhi haath ka kaam hai — account/GPU wahan hai,
    yahan se asal mein nahi chal sakta, isliye file + wajah hi sach hai."""
    import json as _json
    job = {"id": _kaggle_job_id(item),
           "lyrics": payload["lyrics"], "style": payload["style"],
           "bpm": payload["bpm"], "duration": payload["duration"],
           "vocal_language": payload.get("vocal_language", "hi"),
           # Recipe poori: shift/thinking/steps bina Kaggle script
           # default par girta tha (shift 1.0 = galat schedule).
           "thinking": payload.get("thinking", True),
           "steps": payload.get("steps", 8),
           "shift": payload.get("shift", 3.0),
           "seed": payload.get("seed", -1),
           "batch_seeds": _batch_seeds(payload)}
    _rep = item.get("repaint") if isinstance(item, dict) else None
    if isinstance(_rep, dict):
        # Repaint artifact bhi repaint hi rahe: spec gayab ho toh
        # haath se chalaya jobs.json poora gaana redraw karega
        # (hit-trial, band hai) aur best-of-6 bhi kha jayega.
        # Spec adhoora ho toh artifact hi mat banao — galat
        # raasta dene se saaf khaali behtar hai.
        if any(_rep.get(_k) in (None, "") for _k in (
                "src_audio_b64", "src_audio_sha256",
                "repainting_start", "repainting_end")):
            return ""
        job["task_type"] = "repaint"
        job["src_audio_b64"] = _rep["src_audio_b64"]
        job["src_audio_sha256"] = _rep["src_audio_sha256"]
        job["repainting_start"] = float(_rep["repainting_start"])
        job["repainting_end"] = float(_rep["repainting_end"])
        if _rep.get("instruction"):
            job["instruction"] = str(_rep["instruction"])[:500]
        job["batch_seeds"] = _batch_seeds(payload, 3)
    path = os.path.join(out_dir, "ace-kaggle-jobs.json")
    try:
        os.makedirs(out_dir, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            _json.dump({"jobs": [job],
                        # Auto-band ka pakka bandobast notebook mein
                        # hai; ye usi ka likha hua contract hai taaki
                        # koi raasta insaan ke band karne par na tike.
                        "kaggle_auto_stop": {
                            "generation_timeout_seconds": 2700,
                            "final_cell_stops_session": True,
                            "zip_before_stop": "ace_out.zip",
                            "quota_hours_per_week": 30}},
                       f, ensure_ascii=False, indent=2)
        return path
    except OSError:
        return ""


SONG_VOCAL_STYLE_ADDITION = (
    "sparse acoustic piano and soft guitar only, dry upfront male lead "
    "vocal, no reverb, no backing vocals, no heavy drums, sing each "
    "Hindi word slowly and distinctly, short pauses between lines, "
    "clear Hindi enunciation, no mumbling, no humming"
)


def _env_float(env, name, default):
    try:
        v = float(str((env or {}).get(name) or "").strip())
        return v if math.isfinite(v) and v > 0 else default
    except (TypeError, ValueError):
        return default


def song_reserve_minutes(env):
    """Gaane ka asal worst-case reserve (Guarantee-C 28 Dec).

    Purana 55 min andaza tha: Kaggle poll cap hi 35 min hai, uske
    baad HF fallback 3 Space, 6 take vocal jaanch, photo/render/
    derivative — kul 55 se zyada, gaana deadline par queued reh
    jata ya step-kill khata tha. Reserve env caps se banta hai:
    kaggle poll (cap 2100s) + HF fallback (4 x per-space cap:
    3 Space pehla pass + QA-fail par agla Space ek retry, sirf
    configured ho toh) + vocal jaanch 6 + photo/render 12.
    Escalation batch ismein nahi hai — woh deadline guard se tabhi
    chalega jab bacha samay uske worst-case ke liye kaafi ho."""
    env = env if hasattr(env, "get") else {}
    kaggle = min(_env_float(env, "KAGGLE_POLL_MAX_SECONDS", 2100.0),
                 2100.0) / 60.0
    hf = 0.0
    if str(env.get("ACE_ENABLED") or "").strip().lower() == "true" \
            and (str(env.get("HF_TOKEN") or "").strip()
                 or str(env.get("ACE_ANONYMOUS") or "").strip().lower()
                 == "true"):
        hf = 4 * min(_env_float(env, "ACE_FALLBACK_TIMEOUT", 180.0),
                     600.0) / 60.0
    return int(math.ceil(kaggle + hf + 6 + 12))


def _deadline_remaining_minutes(env):
    """Generation deadline tak bache minute, ya None (deadline nahi)."""
    env = env if hasattr(env, "get") else {}
    try:
        epoch = float(env.get("GENERATION_DEADLINE_EPOCH") or 0)
    except (TypeError, ValueError):
        return None
    if epoch <= 0:
        return None
    import time as _tm
    return (epoch - _tm.time()) / 60.0


def _song_escalation_guard(env, item):
    """Usi-run escalation batch ka quota/deadline guard.

    (ok, wajah): deadline bacha samay escalation worst-case
    (kaggle poll + vocal/render buffer) se kam ho toh nahi;
    nightly quota gate ne quota_escalation_allowed=False likha ho
    (route cap mein doosra push nahi samaata) toh nahi."""
    env = env if hasattr(env, "get") else {}
    item = item if isinstance(item, dict) else {}
    if item.get("quota_escalation_allowed") is False:
        return False, ("quota cap mein escalation batch ka doosra "
                       "push nahi samaata")
    remaining_min = _deadline_remaining_minutes(env)
    if remaining_min is not None:
        # Guarantee2-C: purana need kaggle+12 tha — HF fallback,
        # vocal ASR aur photo/render/derivative buffer ginati se
        # bahar the, escalation deadline paar step-kill khata tha.
        # Need ab poora reserve hai (song_reserve_minutes).
        need_min = float(song_reserve_minutes(env))
        if remaining_min < need_min:
            return False, (f"deadline mein {remaining_min:.0f} min "
                           f"bache, escalation worst-case "
                           f"{need_min:.0f} min chahiye")
    return True, ""


# Ledger route naam -> runner route naam (quota gate item par
# quota_route/quota_switched_from likhta hai, runner yahi padhega).
_QUOTA_ROUTE_RUNNER = {
    "cloudflare_flux": "cloudflare", "cloudflare": "cloudflare",
    "agnes": "agnes", "pixabay": "pixabay", "kaggle": "kaggle",
    "hf_zerogpu": "hf_zerogpu", "local": "local",
    "gemini": "gemini", "groq": "groq", "nvidia": "nvidia",
}


def _quota_route_names(item):
    """(pasandeeda, band) runner route naam item ke quota faisle se.

    Guarantee2-C: photo ka alag faisla quota_photo_route mein hai
    (gaane ka quota_route Kaggle hai, photo route usse alag) —
    photo kram wahi padhega, band route quota_photo_switched_from."""
    item = item if isinstance(item, dict) else {}
    pref = _QUOTA_ROUTE_RUNNER.get(
        str(item.get("quota_photo_route")
            or item.get("quota_route") or "").strip().lower())
    banned = _QUOTA_ROUTE_RUNNER.get(
        str(item.get("quota_photo_switched_from")
            or item.get("quota_switched_from") or "")
        .strip().lower())
    if banned == pref:
        banned = None
    return pref, banned


def _ordered_photo_routes(item, routes):
    """Photo route kram quota faisle se: switched_from band,
    quota_route sabse pehle, baaki purana kram."""
    pref, banned = _quota_route_names(item)
    out = [(n, f) for n, f in routes if n != banned]
    if pref:
        out.sort(key=lambda e: 0 if e[0] == pref else 1)
    return out


def _song_improvement_from_vocal(voc, attempt=1, *, lyrics_sha256="",
                                 attempt_total=1, winner_seed=None):
    """Vocal/alignment fail -> agli koshish ka asal escalation.

    Run #77 jad: vocal fail par alignment hota hi nahi, failed
    line vocal_report.lyric_match.line_matches mein hoti hai —
    purana code alignment.lines dhundhta tha, phir reason ko
    colon par kaat kar "lyric match too low..." jaisi bakwaas
    style mein bhej deta tha. Doosri koshish pehli jaisi hi thi
    (wahi duration, wahi arrangement, seed random), isliye
    3/21 phir aaya. Ab har fail par recipe asal mein badalti hai:
    chorus repeat (shabd do baar, ASR ko do mauke), sparse
    arrangement (awaaz aage, music peeche), chhoti duration
    (4 line 60s mein phail kar mumbling banti thi), dheema bpm,
    pakka alag seed. Gate (0.85 + shared line_is_sung)
    bilkul waisa hi; failed-line chunav 2/3 se neeche wali
    line par dhyaan dilata hai, woh gate nahi hai.
    """
    voc = voc if isinstance(voc, dict) else {}
    failed = []
    vr = voc.get("vocal_report") if isinstance(
        voc.get("vocal_report"), dict) else {}
    lm = vr.get("lyric_match") if isinstance(
        vr.get("lyric_match"), dict) else {}
    for entry in lm.get("line_matches") or []:
        if not isinstance(entry, dict):
            continue
        line = entry.get("line")
        matched = entry.get("matched_words")
        total = entry.get("expected_words")
        if (isinstance(line, str) and line.strip()
                and isinstance(matched, (int, float))
                and not isinstance(matched, bool)
                and isinstance(total, (int, float))
                and not isinstance(total, bool) and total > 0
                and matched / total < 2 / 3):
            failed.append(line.strip())
    if not failed:
        alignment = voc.get("alignment") if isinstance(
            voc.get("alignment"), dict) else {}
        for entry in alignment.get("lines") or []:
            if not isinstance(entry, dict):
                continue
            line = entry.get("display_text") or entry.get("line") \
                or entry.get("text")
            words = entry.get("words") or []
            if words:
                matched = sum(1 for w in words if isinstance(w, dict)
                              and w.get("matched") is True)
                total = len(words)
            else:
                matched, total = entry.get("matched"), entry.get("total")
            if (isinstance(line, str) and line.strip()
                    and isinstance(matched, (int, float))
                    and not isinstance(matched, bool)
                    and isinstance(total, (int, float))
                    and not isinstance(total, bool) and total > 0
                    and matched / total < 2 / 3):
                failed.append(line.strip())
    att = attempt if isinstance(attempt, int) and \
        not isinstance(attempt, bool) and attempt >= 1 else 1
    # Caption freeze (run #87 jad): failed lines ya attempt-wise
    # badla caption ACE ke liye naya random draw tha. Har koshish
    # mein wahi ek vocal-forward recipe; failed lines sirf report
    # mein. Run #83 saboot: chorus repeat band, duration ek pass
    # ke hisaab se chhoti.
    addition = SONG_VOCAL_STYLE_ADDITION
    if att >= 2:
        escalation = {"chorus_repeat": False, "duration_cap": 32,
                      "bpm": 76}
    else:
        escalation = {"chorus_repeat": False, "duration_cap": 35,
                      "bpm": 80}
    # Best-of-N seed: pehle jeeta hua seed (winner), warna lyrics
    # hash + kul attempt se naya pakka seed — purane 7702/7703
    # hamesha wahi do seed the (run #87 jad).
    _seed = None
    if att == 1 and isinstance(winner_seed, int) \
            and not isinstance(winner_seed, bool) \
            and 0 <= winner_seed <= 2147483647:
        _seed = winner_seed
    else:
        try:
            import song_factory as _sf
            _total = attempt_total if isinstance(
                attempt_total, int) and not isinstance(
                    attempt_total, bool) and attempt_total >= 1 else 1
            _seed = _sf.deterministic_seed(
                str(lyrics_sha256 or ""), "song-seed-v2",
                str(_total), str(att))
        except Exception:
            _seed = 7702 + att
    escalation["seed"] = _seed
    return {"failed_lines": failed,
            "style_addition": addition,
            "style_sha256": hashlib.sha256(
                addition.encode("utf-8")).hexdigest(),
            "attempt": att,
            "escalation": escalation,
            "seed": _seed,
            "reason": str(voc.get("reason") or "")[:300]}


def _song_style_with_improvement(style, improvement):
    """Style freeze: purani persisted failed-line addition kabhi
    dobara caption mein nahi jaati — sirf ek vocal-forward recipe."""
    # Input-pipe (28 Dec): item style dict/list ho toh str()
    # garbage caption ACE tak jaata tha — sirf asal string.
    base = style.strip() if isinstance(style, str) else ""
    if not isinstance(improvement, dict):
        return base or None
    addition = SONG_VOCAL_STYLE_ADDITION
    if addition in base:
        return base
    return f"{base}, {addition}" if base else addition

def _song_header_lines(item):
    """Item lyrics section header samet (payload structure ke
    liye); _lines() caption/photo ke liye header phenkta hai,
    par ACE ko [Chorus]/[Bridge] asal jagah milna chahiye."""
    if not isinstance(item, dict):
        return []
    raw = (item.get("lines") or item.get("lyrics")
           or item.get("lyric_line") or item.get("lyrics_lines")
           or item.get("script") or "")
    if isinstance(raw, list):
        return [y for x in raw if isinstance(x, str)
                for y in (_strip_control(x).strip(),) if y]
    if isinstance(raw, str):
        return [y for ln in raw.splitlines() if ln.strip()
                for y in (_strip_control(ln.strip(" -*#")).strip(),)
                if y]
    return []


def _align_singing_lines(item, lines):
    """C4: singing_lines header samet di ho toh header wali jagah
    hata kar singable lines se milao; bina-header waisi hi."""
    singing = item.get("singing_lines") if isinstance(item, dict) else None
    if not isinstance(singing, list) or len(singing) == len(lines):
        return singing
    # Header samet lines + bina-header singing: header jagah
    # None daal kar canonical length milao.
    def _hdr(y):
        return (isinstance(y, str) and len(y.strip()) >= 2
                and y.strip().startswith("[")
                and y.strip().endswith("]"))
    if sum(1 for y in lines if not _hdr(y)) == len(singing) \
            and any(_hdr(y) for y in lines):
        out, it = [], iter(singing)
        for y in lines:
            out.append(None if _hdr(y) else next(it))
        return out
    raw = item.get("lines") or item.get("lyrics") or item.get("script")
    if isinstance(raw, str):
        raw = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    if isinstance(raw, list) and len(raw) == len(singing):
        kept = [sv for rv, sv in zip(raw, singing)
                if not (isinstance(rv, str)
                        and len(rv.strip()) >= 2
                        and rv.strip().startswith("[")
                        and rv.strip().endswith("]"))]
        if len(kept) == len(lines):
            return kept
    return singing


def _provider_calls_from_attempts(attempts):
    """Attempts ke structured marker se asal provider call ginati.

    Sirf {"route":..., "provider_call":1} marker gine jate hain;
    text line (take/QA/ghoshna) call nahi hai."""
    counts = {}
    if isinstance(attempts, list):
        for entry in attempts:
            if not isinstance(entry, dict):
                continue
            if entry.get("provider_call") != 1:
                continue
            route = entry.get("route")
            if route in ("kaggle", "hf_zerogpu"):
                counts[route] = counts.get(route, 0) + 1
    return counts


def _run_song(item, out_dir, env):
    """_run_song_inner + provider_calls ginati har return par.

    Guarantee3-route: quota ledger ko asal call ginati result
    mein milegi, attempts text ka andaza nahi."""
    result = _run_song_inner(item, out_dir, env)
    if isinstance(result, dict) \
            and not isinstance(result.get("provider_calls"), dict):
        result = dict(result)
        result["provider_calls"] = _provider_calls_from_attempts(
            result.get("attempts"))
    return result


def _run_song_inner(item, out_dir, env):
    """Phase5 order: canonical lyrics -> Kaggle primary, configured HF
    Spaces backup only when Kaggle is unavailable -> audio QA once. Vocal/
    alignment/photo/render/derivative/acceptance/linkage song_reel
    package raaste mein (_run_reel + run_queued_jobs)."""
    if str(env.get("ACE_ENABLED") or "").strip().lower() == "false":
        return _blocked("ACE_ENABLED=false kill-switch laga hai — "
                        "gaana band")
    import reel_factory as rf
    import song_factory
    lines = _lines(item, limit=None)  # poori lyrics, cap nahi
    header_lines = _song_header_lines(item)
    if not lines and (env.get("ACE_LYRICS") or "").strip():
        lines = rf.current_lyrics(env=env)
        header_lines = list(lines)
    if not lines:
        return _song_wait(
            "WAITING_FOR_LYRICS",
            "gaane ke lyrics job mein nahi hain — WAITING_FOR_LYRICS; "
            "purana gaana dobara nahi gaya jayega", env)
    try:
        record = song_factory.canonical_lyrics_record(
            header_lines or lines,
            str(item.get("title") or "Gaana — Rishabh ke shabd"),
            singing_lines=_align_singing_lines(
                item, header_lines or lines),
            approved_word_map=item.get("pronunciation_approved"))
    except Exception as e:
        return _blocked(f"canonical lyrics fail: {e}"[:300])
    if record.get("status") == "needs-pronunciation-review":
        return _song_wait(
            "WAITING_FOR_LYRICS",
            "pronunciation review baaki hai — WAITING_FOR_LYRICS, "
            "quota nahi jalega; anjaan shabd: "
            + ", ".join(record.get("unknown_words") or [])
            + " — app mein pronunciation_approved {shabd: devanagari} "
            "bharte hi gaana chalega", env,
            {"lyrics_record": record,
             "unknown_words": record.get("unknown_words") or [],
             "pronunciation_suggestions":
                 record.get("pronunciation_suggestions") or {}})
    _singing = [r.get("singing_text") for r in record.get("lines") or []
                if isinstance(r, dict) and r.get("singing_text")]
    # Payload ke liye section tag asal jagah par (arrange
    # normalize karega); floor/guard sirf gaya-hua hissa.
    _singing_tags = [
        (r.get("display_text") if not r.get("singing_text")
         else r.get("singing_text"))
        for r in record.get("lines") or [] if isinstance(r, dict)]
    # 26 Dec (Rishabh shak, parkha): ACE ko shabd pure Devanagari
    # jaane chahiye — Hinglish/Roman leak par quota jalana band.
    # Canonical raasta Devanagari deta hai, par supplied
    # singing_lines Roman ho sakti hain; wahi chhed band.
    if _singing and any(re.search(r"[A-Za-z]", _ln)
                        for _ln in _singing):
        return _song_wait(
            "WAITING_FOR_LYRICS",
            "singing lyrics mein Roman/Hinglish shabd hain — ACE ko "
            "pure Devanagari hi jayenge; pronunciation_approved se "
            "Devanagari roop do, quota nahi jalega", env,
            {"lyrics_record": record})
    _imp = item.get("song_improvement") if isinstance(
        item.get("song_improvement"), dict) else {}
    _esc = _imp.get("escalation") if isinstance(
        _imp.get("escalation"), dict) else {}
    _base_style = next(
        (v.strip() for v in (item.get("style"),
                             item.get("ace_style"),
                             env.get("ACE_STYLE"))
         if isinstance(v, str) and v.strip()), rf.ACE_STYLE)
    # Caption freeze: pehli koshish se hi wahi vocal-forward recipe.
    _style = _song_style_with_improvement(
        _base_style, _imp if _imp else {"frozen": True})
    _dur = item.get("duration")
    if isinstance(_esc.get("duration_cap"), int):
        # 4 line ke liye 60s phaila hua tha; escalation par cap
        # hamesha jeetega (item duration 60 ho tab bhi), duration
        # line-ginati se bandhi, chorus repeat do baar gayegi.
        _cap = max(30, min(_esc["duration_cap"],
                           len(_singing or lines) * 10))
        _dur = min(_dur, _cap) if isinstance(_dur, int) \
            and not isinstance(_dur, bool) else _cap
        # 26 Dec jad: 35/32s cap 4-line (21 shabd) gaane ke liye
        # tha; weekly 8-line 58-80 shabd par wahi cap shabd
        # thoons deta tha — escalation koshish hamesha mumbling.
        _dur = max(_dur, song_factory.word_duration_floor(
            _singing or lines, cap=180))
    elif isinstance(_dur, int) and not isinstance(_dur, bool):
        # Guarantee-C: item duration bina escalation ke bhi
        # shabd-floor se neeche nahi jayegi (ace_payload bhi yahi
        # kasauti dohrata hai, yahan item sach saaf dikhe).
        _dur = max(_dur, song_factory.word_duration_floor(
            _singing or lines))
    _seed_in = _esc.get("seed") if isinstance(
        _esc.get("seed"), int) and not isinstance(
        _esc.get("seed"), bool) else None
    if _seed_in is None:
        # Jeeta hua seed persist hota hai; agli run wahi seed se
        # shuru hoti hai (run #87 jad: har run wahi 7702/7703).
        _win = item.get("song_winner") if isinstance(
            item.get("song_winner"), dict) else {}
        _wseed = _win.get("seed")
        _wsha = _win.get("lyrics_sha256")
        # Output-pipe jaanch 28 Dec: winner store display-lyrics
        # sha karta tha (_lyr_sha_base) aur yahan singing
        # (Devanagari) sha se milan hota tha — dono kabhi barabar
        # nahi, jeeta seed kabhi reuse hi nahi hota tha. Ab store
        # singing sha karega, aur purane persisted winner ke liye
        # display sha bhi qabool hai (dono isi record ke hain,
        # lyrics badli ho toh dono mismatch — galat seed nahi).
        if (isinstance(_wseed, int) and not isinstance(_wseed, bool)
                and 0 <= _wseed <= 2147483647
                and isinstance(_wsha, str) and _wsha
                and _wsha in (record.get("singing_lyrics_sha256"),
                              record.get("display_lyrics_sha256"))):
            _seed_in = _wseed
    try:
        payload = rf.ace_payload(
            _singing_tags or _singing or lines,
            # Escalation ka dheema bpm jeetega — pehle item bpm
            # persisted ho toh escalation bpm kabhi lagta hi nahi
            # tha, recipe badli hi nahi.
            bpm=_esc.get("bpm") or item.get("bpm"),
            duration=_dur,
            style=_style, env=env,
            chorus_repeat=_esc.get("chorus_repeat") is True,
            seed=_seed_in if _seed_in is not None else -1)
    except Exception as e:
        # Input galti (lambi caption/lyrics, Roman leak, galat
        # bpm/duration) crash label nahi — saaf blocked, quota
        # bilkul nahi jala.
        return _blocked(f"ACE input galat hai: {e}"[:400])
    # Kaggle is primary. Legacy "auto" means Kaggle first; a configured
    # HF Spaces backup is attempted only after Kaggle is unavailable.
    # Explicit direct HF routes remain blocked.
    requested_route = str(env.get("ACE_ROUTE") or "kaggle").strip().lower()
    if requested_route == "auto":
        requested_route = "kaggle"
    if requested_route in ("official", "fallback"):
        out = _blocked(
            "HF ZeroGPU route disabled: Channel Manager is Kaggle-only; "
            "set ACE_ROUTE=kaggle")
        out["route"] = "ace-step-kaggle-only"
        return out
    if requested_route != "kaggle":
        return _blocked(
            f"ACE_ROUTE samajh nahi aaya: {requested_route!r} "
            "— is waqt sirf kaggle allowed hai")
    route = "kaggle"
    available = {
        "kaggle": True,
        "hf_official": False,
        "hf_fallback_spaces": False,
    }
    routed = song_factory.song_provider_route(available)
    attempts = []
    if routed.get("status") != "proceed":
        return _waiting(routed.get("final_state") or "WAITING_FOR_FREE_GPU",
                        "Kaggle provider uplabdh nahi: "
                        + str(routed.get("reason") or ""))
    def _audio_done(path, route_name, note):
        try:
            from song_audio_quality import inspect_song_audio
            report = inspect_song_audio(path)
        except Exception as e:
            return _song_wait("QA_FAILED",
                              f"audio QA crash: {e}"[:300], env,
                              {"file": path,
                               "artifact": os.path.basename(path)})
        if not isinstance(report, dict) or report.get("ok") is not True:
            probs = "; ".join(str(x) for x in
                              (report or {}).get("problems") or ["unknown"])
            print(f"[ace-step] audio QA FAIL route={route_name} "
                  f"wajah={probs[:300]}", flush=True)
            return _song_wait(
                "QA_FAILED",
                f"audio QA fail ({route_name}): {probs}"[:400], env,
                {"file": path, "artifact": os.path.basename(path),
                 "audio_report": report, "route": route_name})
        print(f"[ace-step] audio QA PASS route={route_name} "
              f"duration={report.get('duration_seconds')} "
              f"codec={report.get('codec')} "
              f"channels={report.get('channels')}", flush=True)
        return _done(path, os.path.basename(path),
                     {"route": route_name, "generation_note": note,
                      "audio_report": report,
                      "audio_sha256": report.get("audio_sha256") or "",
                      "lyrics_record": record,
                      "lyrics_id": record.get("lyrics_id"),
                      "chorus_repeat": payload.get("chorus_repeat") is True,
                      "seed": payload.get("seed"),
                      "style_sha256": hashlib.sha256(
                          str(payload.get("style") or "").encode(
                              "utf-8")).hexdigest(),
                      "lyrics_sha256": record.get(
                          "singing_lyrics_sha256"),
                      "attempts": attempts})

    quota_hit = False
    kaggle_result = {}
    kaggle_qa_fail = {}

    def _nonempty_audio_artifact(path):
        try:
            return (isinstance(path, str) and bool(path)
                    and os.path.isfile(path) and os.path.getsize(path) > 0)
        except OSError:
            return False

    def _kaggle_safe_detail(value, kaggle_api):
        raw = str(value or "").strip()
        try:
            raw = kaggle_api._redact(raw, env)
        except Exception:
            pass  # C49:OPTIONAL-FEATURE
        return raw[:320]

    def _try_kaggle():
        """Kaggle primary; preserve exact redacted failure, not status alone."""
        import kaggle_api
        if not kaggle_api.configured(env):
            kaggle_result.clear()
            kaggle_result.update({
                "status": "waiting",
                "error": "KAGGLE_USERNAME/KAGGLE_KEY missing or invalid",
            })
            line = "kaggle: credentials missing/invalid"
            attempts.append(line)
            print("[ace-step] " + line, flush=True)
            return None, _kaggle_jobs_file(item, payload, out_dir) or ""
        kjob = {"id": _kaggle_job_id(item),
                "lyrics": payload["lyrics"], "style": payload["style"],
                "bpm": payload["bpm"], "duration": payload["duration"],
                "vocal_language": payload.get("vocal_language", "hi"),
                # Model recipe Kaggle tak poori jaye: shift/thinking/
                # steps pehle job mein the hi nahi, Kaggle script ke
                # default par nirbhar tha (shift default 1.0 = galat).
                "thinking": payload.get("thinking", True),
                "steps": payload.get("steps", 8),
                "shift": payload.get("shift", 3.0),
                "seed": payload.get("seed", -1)}
        # Repaint (29 Dec): near-miss gaana src bankar jaata hai,
        # model gayab hissa andar se dobara gaata hai — kaat-jod
        # nahi. Spec adhoora ho toh push se pehle saaf fail.
        _rep_spec = item.get("repaint") if isinstance(
            item.get("repaint"), dict) else None
        if _rep_spec is not None:
            for _rk in ("src_audio_b64", "src_audio_sha256",
                        "repainting_start", "repainting_end"):
                if _rep_spec.get(_rk) in (None, ""):
                    kaggle_result.clear()
                    kaggle_result.update({
                        "status": "error",
                        "error": f"repaint spec mein {_rk} gayab "
                                 "hai — push roka"})
                    attempts.append(
                        "kaggle: repaint spec adhoora, push roka")
                    return None, ""
            kjob["task_type"] = "repaint"
            kjob["src_audio_b64"] = _rep_spec["src_audio_b64"]
            kjob["src_audio_sha256"] = \
                _rep_spec["src_audio_sha256"]
            kjob["repainting_start"] = float(
                _rep_spec["repainting_start"])
            kjob["repainting_end"] = float(
                _rep_spec["repainting_end"])
            if _rep_spec.get("instruction"):
                kjob["instruction"] = str(
                    _rep_spec["instruction"])[:500]
        # Best-of-N seeds (run #87 jad): 6-8 alag seed ek hi Kaggle
        # job mein, wahi recipe; best take _run_reel mein chuna jata hai.
        try:
            _best_of = int(str(env.get("ACE_BEST_OF") or "6").strip())
        except (TypeError, ValueError):
            _best_of = 6
        _best_of = max(1, min(8, _best_of))
        if _best_of > 1:
            kjob["batch_seeds"] = _batch_seeds(payload, _best_of)
        _kenv = dict(env)
        _kver = item.get("kaggle_kernel_version")
        if isinstance(_kver, int) and not isinstance(_kver, bool) and _kver > 0:
            _kenv["KAGGLE_CHECK_EXISTING_FIRST"] = "1"
        else:
            _kver = None
        try:
            kres = kaggle_api.run_song_job(
                kjob, out_dir, env=_kenv, expected_version=_kver)
        except Exception as e:
            kres = {"status": "error",
                    "error": _kaggle_safe_detail(e, kaggle_api)}
        if not isinstance(kres, dict):
            kres = {"status": "error",
                    "error": "invalid result: " +
                             _kaggle_safe_detail(repr(kres), kaggle_api)}
        else:
            # Preserve Kaggle API/network/status detail for Chotu and
            # nightly summary; the provider key is redacted by kaggle_api.
            kres = dict(kres)
            if kres.get("error"):
                kres["error"] = _kaggle_safe_detail(kres["error"], kaggle_api)
            if kres.get("detail"):
                kres["detail"] = _kaggle_safe_detail(kres["detail"], kaggle_api)
        kaggle_result.clear()
        kaggle_result.update(kres)
        status = str(kres.get("status") or "unknown")
        detail = str(kres.get("error") or kres.get("detail") or "").strip()
        line = "kaggle: " + status + ((" — " + detail) if detail else "")
        attempts.append(line[:420])
        # Guarantee3-route: asal provider call ka structured
        # marker — ledger attempts ke text (take/QA/ghoshna
        # line) gin kar 1 push ko 4 gin leta tha, roz cap 4
        # ek hi gaane mein jhootha khatm ho jata tha.
        # pushed=False (check-existing/queue-dead, naya push
        # nahi) par marker nahi; flag gayab (purana/mock
        # result) par conservative 1.
        if kres.get("pushed") is not False:
            attempts.append({"route": "kaggle", "provider_call": 1})
        print("[ace-step] " + line[:420], flush=True)
        if status == "audio-ready":
            # Provider status/file presence is not acceptance. Always pass
            # bytes through ffprobe/PCM QA so malformed audio becomes QA_FAILED.
            _takes = kres.get("takes") if isinstance(
                kres.get("takes"), list) else None
            _cands = []
            if _takes:
                for _ti, _t in enumerate(_takes):
                    if (isinstance(_t, dict)
                            and _t.get("status") == "audio-ready"
                            and _nonempty_audio_artifact(
                                _t.get("audio_file"))):
                        _cands.append(_t)
                    else:
                        # Guarantee2-A: har fail take ki wajah log
                        # mein — pehle sirf aakhiri QA wajah bachta
                        # tha, baaki take gum ho jate the.
                        _tw = ""
                        if isinstance(_t, dict):
                            _tw = str(_t.get("error")
                                      or _t.get("status") or "")
                            if _t.get("status") == "audio-ready":
                                _tw = "audio-ready par file missing/empty"
                        attempts.append(
                            f"kaggle take {_ti + 1} fail: "
                            + _tw[:240])
            elif _nonempty_audio_artifact(kres.get("audio_file")):
                _cands.append(kres)
            if not _cands:
                # Guarantee2-A: status audio-ready par file
                # missing/empty/corrupt takes — ye provider fail
                # hai, HF backup chalega. Pehle status audio-ready
                # dekh kar fallback ruk jata tha aur gaana wahi
                # khatm ho jata tha.
                kaggle_result["status"] = "error"
                kaggle_result["error"] = (
                    "Kaggle audio-ready par usable audio file "
                    "missing/empty hai — provider fail, HF backup "
                    "try hoga")
                attempts.append("kaggle: " + kaggle_result["error"])
                return None, _kaggle_jobs_file(
                    item, payload, out_dir) or ""
            _done_takes = []
            _last_qa = None
            for _t in _cands:
                _d = _audio_done(
                    _t["audio_file"], "ace-step-kaggle-api",
                    f"Kaggle API gaana (best-of-{len(_cands)}), "
                    f"{len(lines)} line")
                if _d.get("generation_status") == "done":
                    _d = dict(_d)
                    if isinstance(_t.get("seed"), int) and not isinstance(
                            _t.get("seed"), bool):
                        _d["seed"] = _t.get("seed")
                    _d["take_id"] = _t.get("job_id") or _t.get("id")
                    _done_takes.append(_d)
                else:
                    _last_qa = _d
                    attempts.append(
                        "kaggle take audio QA fail (seed="
                        + str(_t.get("seed")) + "): "
                        + str(_d.get("generation_error")
                              or "")[:240])
            if _done_takes:
                _best_take = dict(_done_takes[0])
                if len(_done_takes) > 1:
                    _best_take["takes"] = _done_takes
                    _best_take["batch_of"] = len(_cands)
                _best_take["attempts"] = list(attempts)
                return _best_take, ""
            if _last_qa is not None:
                # Audio QA fail = provider fail (17 Dec har-line 3):
                # HF backup ek baar try hoga, QA gate wahan bhi waisa
                # hi sakht. Kaggle QA wajah bacha ke rakho.
                kaggle_qa_fail.clear()
                kaggle_qa_fail.update(_last_qa)
                attempts.append(
                    "kaggle audio QA fail — HF backup try hoga: "
                    + str(_last_qa.get("generation_error") or "")[:300])
                return None, _kaggle_jobs_file(item, payload, out_dir) or ""
        return None, _kaggle_jobs_file(item, payload, out_dir) or ""

    # Exactly one Kaggle attempt. On provider failure, only an explicitly
    # enabled/authenticated HF Spaces backup may run; audio QA remains same.
    # Guarantee-C: quota gate ne kaggle 100% par hf_zerogpu switch
    # kiya ho toh runner wahi padhega — Kaggle push hi nahi hoga,
    # seedha HF backup chalega (pehle switch kagaz par tha, runner
    # phir bhi Kaggle quota jalata tha).
    kaggle_file = ""
    # Gaana route faisla quota_route se hi (photo route alag hai).
    _q_pref = _QUOTA_ROUTE_RUNNER.get(
        str(item.get("quota_route") or "").strip().lower())
    _q_banned = _QUOTA_ROUTE_RUNNER.get(
        str(item.get("quota_switched_from") or "").strip().lower())
    if _q_pref == "hf_zerogpu" and _q_banned == "kaggle":
        kaggle_result.update({
            "status": "error",
            "error": "quota route switch: kaggle quota 100% khatm "
                     "— hf_zerogpu par switch, Kaggle push roka"})
        attempts.append("kaggle: quota switch se roka "
                        "(hf_zerogpu pasandeeda)")
        done = None
        kaggle_file = _kaggle_jobs_file(item, payload, out_dir) or ""
    else:
        done, kaggle_file = _try_kaggle()
    if done is not None:
        return done
    status = str(kaggle_result.get("status") or "").lower()
    reason = str(kaggle_result.get("error") or
                 kaggle_result.get("detail") or "").strip()
    fallback_reason = ""
    # Gehri jaanch 22 Dec: running_timeout = poll budget (2400s)
    # khatm, kernel shayad ab bhi chal raha hai — par is run mein
    # uska output milega hi nahi, isliye HF backup (alag provider,
    # dusra Kaggle push nahi) rokna gaana-proof ko us raat ke liye
    # maar deta tha. Sirf taaza queued/running haal backup roke;
    # poll-timeout par HF chalega, Kaggle output agle run ke
    # check-existing se uth sakta hai (novelty gate duplicate
    # registration rokega).
    kaggle_poll_timeout = (
        str(kaggle_result.get("existing_state") or "").lower()
        in ("running_timeout", "queued_timeout"))
    kaggle_still_running = (
        status in ("queued", "running") and not kaggle_poll_timeout)
    if kaggle_poll_timeout:
        attempts.append(
            "kaggle poll budget khatm — "
            "HF backup try hoga")
    if isinstance(item.get("repaint"), dict) \
            and status != "audio-ready":
        # Repaint sirf Kaggle ACE par hai; HF Spaces repaint
        # leta hi nahi — wahan poora gaana redraw hota jo
        # hit-trial hai aur Rishabh ne band kiya hai. Wajah
        # saaf dekar ruko, caller escalation/fallback dekhega.
        attempts.append(
            "repaint kaggle fail — HF redraw band hai")
        _out_rep = _song_wait(
            "WAITING_FOR_VOCAL_REVIEW",
            "ACE repaint nahi chala: "
            + (reason or status or "kaggle fail")[:400],
            env, {"route": "ace-repaint-kaggle",
                  "attempts": attempts})
        return _out_rep
    if (status != "audio-ready" or kaggle_qa_fail) \
            and not kaggle_still_running:
        fallback_allowed = (
            str(env.get("ACE_ENABLED") or "").strip().lower() == "true"
            and bool(str(env.get("HF_TOKEN") or "").strip()
                     or str(env.get("ACE_ANONYMOUS") or "").strip().lower()
                     == "true"))
        if fallback_allowed:
            # Guarantee2-A: HF audio QA fail / file missing par
            # wahi rukna band — agle Space par naye seed se ek
            # retry (reserve mein 4th Space gina hai). Provider
            # error par retry nahi (quota wahi hai), QA gate
            # dono baar waisa hi sakht hai.
            _fb_payload = payload
            _first_hf_qa = None
            _first_hf_wajah = ""
            for _fb_try in (1, 2):
                try:
                    fallback = ACE_SUBMITTERS["fallback"](
                        _fb_payload, out_dir, env)
                except Exception as e:
                    fallback = {"status": "error",
                                "error": str(e)}
                if not isinstance(fallback, dict):
                    fallback = {"status": "error",
                                "error": f"invalid fallback result: "
                                         f"{type(fallback).__name__}"}
                fallback_status = str(
                    fallback.get("status") or "unknown").lower()
                fallback_error = str(
                    fallback.get("error")
                    or fallback.get("detail") or "").strip()
                token = str(env.get("HF_TOKEN") or "")
                if token:
                    fallback_error = fallback_error.replace(
                        token, "[REDACTED]")
                fb_attempts = fallback.get("attempts")
                fallback_attempt_details = []
                if isinstance(fb_attempts, list) and fb_attempts:
                    for attempt in fb_attempts:
                        if not isinstance(attempt, dict):
                            continue
                        part = "hf fallback " + str(
                            attempt.get("space") or "space") + ": " \
                            + str(attempt.get("status") or "unknown")
                        if attempt.get("error"):
                            attempt_error = str(attempt["error"])
                            if token:
                                attempt_error = attempt_error.replace(
                                    token, "[REDACTED]")
                            part += " — " + attempt_error
                        fallback_attempt_details.append(part)
                        attempts.append(part[:420])
                        # Guarantee3-route: har Space try ek asal
                        # ZeroGPU call hai — structured marker.
                        attempts.append(
                            {"route": "hf_zerogpu",
                             "provider_call": 1,
                             "space": str(attempt.get("space")
                                          or "space")})
                else:
                    attempts.append(
                        "hf fallback: " + fallback_status
                        + ((" — " + fallback_error[:300])
                           if fallback_error else ""))
                    # Attempts list nahi aayi par fallback asal
                    # mein chala (dry-run nahi) — 1 call gino.
                    if fallback_status != "dry-run":
                        attempts.append(
                            {"route": "hf_zerogpu",
                             "provider_call": 1})
                _hf_qa = None
                if fallback_status == "audio-ready":
                    fallback_audio = fallback.get("audio_file")
                    if _nonempty_audio_artifact(fallback_audio):
                        hf_done = _audio_done(
                            fallback_audio,
                            "ace-step-hf-spaces-fallback",
                            f"HF Spaces backup after Kaggle failure, "
                            f"{len(lines)} lyric lines")
                        # Input-pipe (28 Dec): openvoicelabs seed
                        # leta hi nahi — wahan payload seed jeeta
                        # seed bolkar persist hota tha, jhooth tha.
                        if fallback.get("space") in (
                                "tk-ace-step", "yfc-demo") \
                                and isinstance(
                                    _fb_payload.get("seed"), int):
                            hf_done["seed"] = _fb_payload["seed"]
                        else:
                            hf_done.pop("seed", None)
                            hf_done["seed_note"] = (
                                "HF Space seed nahi leta — jeeta "
                                "seed record nahi hai")
                        if hf_done.get("generation_status") == "done":
                            hf_done["attempts"] = attempts
                            return hf_done
                        _hf_qa = hf_done
                        fallback_error = str(
                            hf_done.get("generation_error") or "")
                    else:
                        fallback_error = (
                            "audio-ready status par file missing/empty"
                            + (("; " + fallback_error)
                               if fallback_error else ""))
                        _hf_qa = _song_wait(
                            "QA_FAILED",
                            "HF fallback " + fallback_error, env,
                            {"route": "ace-step-hf-spaces-fallback"})
                if _hf_qa is not None and _fb_try == 1:
                    _first_hf_qa = _hf_qa
                    _first_hf_wajah = fallback_error
                    _spaces = ["tk-ace-step", "openvoicelabs",
                               "yfc-demo"]
                    _cur = str(fallback.get("space") or "")
                    _next = _spaces[(_spaces.index(_cur) + 1) % 3] \
                        if _cur in _spaces else _spaces[1]
                    _fb_payload = dict(payload)
                    _fb_payload["seed"] = \
                        song_factory.deterministic_seed(
                            payload.get("lyrics"),
                            payload.get("style"),
                            payload.get("seed"), "hf-qa-retry")
                    _fb_payload["_fallback_order"] = [_next]
                    attempts.append(
                        "hf fallback audio QA fail — agle Space "
                        f"({_next}) par naye seed se retry: "
                        + fallback_error[:240])
                    continue
                fallback_reason = (
                    fallback_error
                    or "; ".join(fallback_attempt_details)[:600]
                    or fallback_status)
                if _hf_qa is not None:
                    # Dusri koshish bhi QA fail: QA sach ke saath
                    # dono wajah, generic blocked mein jad na chhupe.
                    _out_qa = dict(_hf_qa)
                    _err = str(_out_qa.get("generation_error") or "")
                    if _first_hf_wajah:
                        _err += ("; pehli HF koshish bhi QA fail: "
                                 + _first_hf_wajah)
                    if kaggle_qa_fail:
                        _err += ("; Kaggle audio QA bhi fail tha: "
                                 + str(kaggle_qa_fail.get(
                                     "generation_error") or ""))
                    _out_qa["generation_error"] = _err[:900]
                    _out_qa["attempts"] = attempts
                    if kaggle_poll_timeout:
                        _hkv = kaggle_result.get("kernel_version")
                        if isinstance(_hkv, int) \
                                and not isinstance(_hkv, bool) \
                                and _hkv > 0:
                            _out_qa["kaggle_kernel_version"] = _hkv
                    return _out_qa
                break
            if _first_hf_qa is not None and fallback_reason:
                # Pehli HF QA fail, retry provider error: QA sach
                # bacha rahe, retry wajah saath jude.
                _out_qa = dict(_first_hf_qa)
                _out_qa["generation_error"] = (
                    str(_out_qa.get("generation_error") or "")
                    + "; HF retry bhi fail: "
                    + fallback_reason)[:900]
                _out_qa["attempts"] = attempts
                if kaggle_poll_timeout:
                    _hkv = kaggle_result.get("kernel_version")
                    if isinstance(_hkv, int) \
                            and not isinstance(_hkv, bool) and _hkv > 0:
                        _out_qa["kaggle_kernel_version"] = _hkv
                return _out_qa
        else:
            attempts.append(
                "hf fallback: skipped (ACE_ENABLED=true and HF_TOKEN or "
                "ACE_ANONYMOUS=true required)")
            fallback_reason = "HF Spaces backup not configured"
    elif kaggle_still_running:
        attempts.append("hf fallback: skipped (Kaggle run still active)")
        fallback_reason = "backup skipped: Kaggle run still active"
    else:
        reason = reason or "Kaggle audio-ready par audio file missing/empty"
        fallback_reason = "backup skipped: Kaggle returned audio-ready"
    if kaggle_qa_fail and fallback_reason.startswith(
            "HF Spaces backup not configured"):
        out = dict(kaggle_qa_fail)
        out["generation_error"] = (
            str(out.get("generation_error") or "")
            + "; HF Spaces backup not configured — dusra provider "
              "try nahi hua")[:900]
        out["attempts"] = attempts
        return out
    if kaggle_qa_fail:
        reason = (reason + "; " if reason else "") + (
            "Kaggle audio QA fail: "
            + str(kaggle_qa_fail.get("generation_error") or ""))
    reason_low = reason.lower()
    quota_wait = classify_reason(reason)[1]
    quota_wait = quota_wait or kaggle_still_running
    credential_fault = any(mark in reason_low for mark in (
        "credential", "username", "kaggle_key", "unauthorized",
        "http error 401", "http error 403", "forbidden"))
    message = "Kaggle primary: " + (reason or status or "unknown")
    if fallback_reason:
        message += "; HF Spaces backup: " + fallback_reason
    fallback_low = fallback_reason.lower()
    quota_wait = quota_wait or classify_reason(fallback_reason)[1]
    if quota_wait or (status == "waiting" and not credential_fault):
        out = _waiting("WAITING_FOR_FREE_GPU",
                       message + " — verified audio nahi mila; GPU/queue wait")
    else:
        out = _blocked(message
                        + " — Kaggle/HF Spaces provider ya credentials fix required")
    if kaggle_qa_fail and not quota_wait:
        # QA fail asal haal hai — HF bhi fail ho toh QA_FAILED
        # bacha rahe, generic blocked mein jad na chhupe.
        out["song_wait_status"] = "QA_FAILED"
    if kaggle_file:
        out["artifact"] = os.path.basename(kaggle_file)
        out["file"] = kaggle_file
    out["route"] = "ace-step-kaggle"
    out["attempts"] = attempts
    _kv = kaggle_result.get("kernel_version")
    if isinstance(_kv, int) and not isinstance(_kv, bool) and _kv > 0:
        out["kaggle_kernel_version"] = _kv
    return out

def _run_image(item, out_dir, env):
    # Normalize env (None => {})
    env = env or {}

    # Determine which photo-quality services are configured
    has_cf = bool((env.get("CLOUDFLARE_ACCOUNT_ID") or env.get("CF_ACCOUNT_ID"))
                  and (env.get("CLOUDFLARE_API_TOKEN") or env.get("CF_API_TOKEN")))
    has_agnes = bool((env.get("AGNES_API_KEY") or "").strip())
    has_pixabay = bool((env.get("PIXABAY_API_KEY") or "").strip())
    if not has_cf and not has_agnes and not has_pixabay:
        return _blocked("photo-quality image key nahi hai "
                        "(CLOUDFLARE_API_TOKEN+ACCOUNT_ID ya "
                        "AGNES_API_KEY GitHub Secret chahiye) — "
                        "painting-jaisi draft route (Pollinations/OVH) "
                        "niyam se band hai, isliye image nahi bani")

    import gen_images
    import io
    from PIL import Image

    prompt = (item.get("image_prompt") or item.get("prompt")
              or item.get("topic") or item.get("title") or "")
    if not str(prompt).strip():
        return _blocked("image prompt khaali hai — title/topic/prompt do")
    # A10: har prompt-builder sanitize (banned shabd route tak nahi)
    from real_photo_rules import sanitize_banned_style as _sbs10
    prompt = _sbs10(str(prompt))

    # Sanitize id for safe filename
    raw_id = item.get('id') or ''
    safe_id = re.sub(r'[^A-Za-z0-9_-]', '_', str(raw_id))
    if not safe_id:
        safe_id = 'image'

    os.makedirs(out_dir, exist_ok=True)
    base_path = os.path.join(out_dir, safe_id)

    # Dimension validation helper
    def validate_dim(val, default, dim_name):
        if val is None:
            return default
        if isinstance(val, bool):
            raise ValueError(f"{dim_name} bool nahi ho sakta")
        if isinstance(val, float):
            raise ValueError(f"{dim_name} float nahi ho sakta")
        if isinstance(val, str):
            if not val.strip().isdigit():
                raise ValueError(f"{dim_name} numeric string hona chahiye")
            val = int(val)
        elif isinstance(val, int):
            pass
        else:
            raise ValueError(f"{dim_name} invalid type {type(val).__name__}")
        if val < 256 or val > 2048:
            raise ValueError(f"{dim_name} 256..2048 ke andar hona chahiye")
        return val

    try:
        width = validate_dim(item.get("width"), 576, "width")
        height = validate_dim(item.get("height"), 1024, "height")
    except ValueError as e:
        return _blocked(str(e))

    # Helper to redact secrets from error messages
    def redact(text):
        for v in env.values():
            if isinstance(v, str) and len(v) >= 8:
                text = text.replace(v, '<redacted>')
        return text

    errors = []
    attempts = []
    # Guarantee-C: quota route-switch runner padhe (band route
    # try nahi, pasandeeda pehle).
    for name, fn in _ordered_photo_routes(item, gen_images.ROUTES):
        if name not in gen_images.PHOTO_QUALITY_ROUTES:
            continue
        # Gate by available credentials
        if name == "cloudflare" and not has_cf:
            continue
        if name == "agnes" and not has_agnes:
            continue
        if name == "pixabay" and not has_pixabay:
            continue
        # Retry transient quality-provider failures; never use draft image routes.
        for _try in range(3):
            try:
                # Seed fixed 42 tha: wahi prompt dobara = wahi photo =
                # novelty duplicate par photo_post har rerun blocked
                # (dawn/dusk #18). Seed job+prompt+din se banta hai —
                # naya din/naya job nayi photo, exact duplicate phir bhi
                # novelty gate par rukega.
                import datetime as _dt
                import hashlib as _hl2
                # Retry/requeue par wahi seed = wahi photo = novelty
                # duplicate par hamesha blocked. retry_count + try
                # seed mein hai — nayi koshish, nayi photo.
                _rc = item.get("retry_count")
                _rc = _rc if isinstance(_rc, int) and not isinstance(
                    _rc, bool) and _rc >= 0 else 0
                _seed_src = (f"{item.get('id')}|{prompt}|"
                             f"{_dt.date.today().isoformat()}|"
                             f"r{_rc}|t{_try}")
                _seed = int(_hl2.sha256(
                    _seed_src.encode()).hexdigest()[:8], 16) % 100000
                scene = gen_images.scene_prompt(str(prompt))
                # Teesri trial: landscape maang par Agnes portrait
                # bandha tha, galat photo done ho jati thi.
                _rw, _rh = (((1312, 736) if width > height
                             else (736, 1312)) if name == "agnes"
                            else (width, height))
                data = fn(scene, w=_rw, h=_rh, seed=_seed)

                # Validate data type
                if not isinstance(data, (bytes, bytearray)):
                    raise RuntimeError(f"bytes nahi aaya ({type(data).__name__})")

                if len(data) < 5000:
                    raise RuntimeError(f"image nahi aayi ({len(data)} bytes)")
                if not gen_images._is_image(data):
                    raise RuntimeError("image magic bytes match nahi karte")

                # Full decode with PIL
                image = Image.open(io.BytesIO(bytes(data)))
                image.load()  # force full decode
                fmt = image.format
                if fmt not in ("JPEG", "PNG", "WEBP"):
                    raise RuntimeError(f"unsupported format: {fmt}")

                w_img, h_img = image.size
                if min(w_img, h_img) < 512:
                    raise RuntimeError(f"image chhoti hai ({w_img}x{h_img})")

                # Aspect ratio within 25% of requested
                requested_aspect = _rw / _rh
                actual_aspect = w_img / h_img
                # 19 Dec doosri jaanch: Agnes 2.1 fallback
                # 768x1024/1024x768 deta hai -- 25% se bahar
                # hokar hamesha reject hota tha, 2.5 mare toh
                # photo band. 2.1 size ko saaf chhoot.
                _agnes21 = (w_img, h_img) in ((768, 1024),
                                              (1024, 768)) or (
                    w_img == h_img and w_img >= 512)
                if not _agnes21 and abs(
                        requested_aspect - actual_aspect
                        ) / requested_aspect > 0.25:
                    raise RuntimeError(
                        f"aspect ratio galat hai (requested {requested_aspect:.2f}, "
                        f"got {actual_aspect:.2f})")

                # Extension from actual format
                ext_map = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
                ext = ext_map[fmt]
                path = base_path + ext

                # Safety: path must stay inside out_dir
                real_out = os.path.realpath(out_dir)
                real_path = os.path.realpath(path)
                assert os.path.commonpath([real_out, real_path]) == real_out, \
                    "path out_dir ke bahar hai"

                with open(path, "wb") as f:
                    f.write(data)
                _source_bytes = bytes(data)
                _source_sha = hashlib.sha256(_source_bytes).hexdigest()
                _prompt_sha = hashlib.sha256(scene.encode("utf-8")).hexdigest()
                if name == "cloudflare":
                    _model = str(getattr(gen_images, "_last_cf_model", "") or "")
                else:
                    _model = str(gen_images._route_provenance_model(name, fn) or "")
                if not _model.strip() or _model.strip().lower() == "unknown":
                    raise RuntimeError("provider model provenance unavailable")
                _route_proof = {
                    "version": 1, "verified": True, "source": "generated",
                    "route": name, "model": _model[:160],
                    "source_sha256": _source_sha, "source_bytes": len(_source_bytes),
                    "source_width": w_img, "source_height": h_img,
                    "prompt_sha256": _prompt_sha, "seed": _seed,
                }
                attempts.append({"route": name, "try": _try + 1, "ok": True})
                return _done(path, os.path.basename(path), {
                    "route": name, "image_route": name, "image_model": _model[:160],
                    "image_route_proof": _route_proof,
                    "photo_route": name, "photo_model": _model[:160],
                    "photo_sha256": _source_sha,
                    "photo_bytes": len(_source_bytes),
                    "photo_width": w_img, "photo_height": h_img,
                    "photo_attempts": attempts})


            except Exception as e:  # noqa: BLE001
                _em = str(e).lower()
                if classify_reason(str(e))[0] == "QUOTA_WAIT":
                    errors.append(redact(f"{name}: {e}"))
                    attempts.append({"route": name,
                                     "try": _try + 1, "ok": False,
                                     "error": "quota"})
                    break
                # Guarantee2-B: mari key/config par wahi route 3
                # baar ghumana samay barbaad hai — turant agla
                # route (Agnes/Pixabay rescue ko mauka mile).
                _el = str(e).lower()
                if any(k in _el for k in (
                        "401", "403", "credentials missing",
                        "api_key missing", "invalid account")):
                    errors.append(redact(f"{name}: {e}"))
                    attempts.append({"route": name,
                                     "try": _try + 1, "ok": False,
                                     "error": "permanent"})
                    break
                msg = redact(f"{name} try{_try + 1}: {e}")
                if len(msg) > 300:
                    msg = msg[:300] + "..."
                errors.append(msg)
                attempts.append({"route": name, "try": _try + 1,
                                 "ok": False, "error": msg[:160]})
                if _try < 2:
                    import time as _time
                    _sleep = env.get("PHOTO_RETRY_SLEEP_SECONDS")
                    try:
                        _delay = float(_sleep) if _sleep is not None else 2.0 * (2 ** _try)
                    except (TypeError, ValueError):
                        _delay = 2.0 * (2 ** _try)
                    if _delay > 0:
                        _time.sleep(min(_delay, 30.0))

    if errors:
        _joined = " | ".join(errors)
        if classify_reason(_joined)[0] == "QUOTA_WAIT":
            _out = _waiting("WAITING_FOR_FREE_QUOTA",
                            "photo quota khatm: " + _joined)
        else:
            _out = _blocked("photo route fail: " + _joined)
        # Teesri trial: fail call bhi ledger mein gine, attempts
        # result mein rakho (pehle blocked par zero ginati thi).
        _out["attempts"] = attempts
        _out["photo_attempts"] = attempts
        return _out
    return _blocked("photo route fail: koi route available nahi")



# ---------------- photo_post: asal photo + caption render ----------------
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


def _photo_caption_lines(item):
    """Return true lyric lines, never promote an ordinary reel script.

    Explicit lyrics fields are authoritative. A script is accepted only
    when the job is unambiguously a song master/derivative; generic
    photo_post scripts/topics must not become the on-image caption.
    Run #74b: sanitize_caption_lines() se guzarkar hook/meta/prompt hatao.
    """
    _hook_val = (item.get("hook_text") or item.get("hook_line")) if isinstance(item, dict) else None

    def _clean_out(raw_lines):
        try:
            import reel_factory as _rf_cap
            return _rf_cap.sanitize_caption_lines(raw_lines, hook_text=_hook_val)
        except Exception:
            # Run #75 fail-closed: sanitizer toote toh meta/prompt caption
            # mein kabhi na ghuse; pipeline bhi na ruke (khaali caption).
            return []

    def _split(val):
        if not isinstance(val, str):
            return []
        return [ln.strip() for ln in val.replace("|", "\n").splitlines()
                if ln.strip()]

    _lyr = item.get("lyrics_record")
    if isinstance(_lyr, dict) and isinstance(_lyr.get("lines"), list):
        lines = []
        for row in _lyr["lines"]:
            if isinstance(row, dict):
                lines.extend(_split(row.get("display_text") or row.get("text")))
            elif isinstance(row, str):
                lines.extend(_split(row))
        if lines:
            return _clean_out(lines)
    elif isinstance(_lyr, list):
        lines = []
        for row in _lyr:
            if isinstance(row, str):
                lines.extend(_split(row))
            elif isinstance(row, dict):
                lines.extend(_split(row.get("display_text") or row.get("text")))
        if lines:
            return _clean_out(lines)

    lines = _split(item.get("lyrics"))
    if lines:
        return _clean_out(lines)
    if isinstance(item.get("lines"), list):
        lines = []
        for ln in item["lines"]:
            lines.extend(_split(ln) if isinstance(ln, str) else
                         _split(ln.get("display_text") or ln.get("text"))
                         if isinstance(ln, dict) else [])
        if lines:
            return _clean_out(lines)

    _kinds = {
        str(item.get(k) or "").strip().lower()
        for k in ("kind", "generation_kind", "reel_kind")
    }
    _is_song = bool(_kinds & {"song", "song_reel", "song_master"})
    if _is_song:
        lines = _split(item.get("script"))
        if lines:
            return _clean_out(lines)

    # 18 Dec: caption field social caption/label hai, lyrics
    # kabhi nahi — multiline ho tab bhi photo par nahi jayegi.
    return []



def _photo_regen_improvement(review, expected):
    """Visual review fail ki wajah -> agli koshish ka sudhaar.

    18 Dec dusra aadesh: bigdi photo sirf rukni nahi, wajah ke
    sudhaar ke saath dobara banni chahiye. Model ki raw wajah
    prompt mein nahi ghusti (injection band) — sirf jaanche hue
    field/keyword se pakka sudhaar banta hai.
    """
    review = review if isinstance(review, dict) else {}
    reason = str(review.get("reason") or "").lower()
    fixes = ["no text, no caption, no letters, no watermark "
             "anywhere in the image"]
    if any(w in reason for w in ("blur", "dhundla", "soft focus",
                                  "low resolution", "pixel")):
        fixes.append("sharp focus, crisp fine detail, "
                     "high resolution photograph")
    if review.get("detail_ok") is not True or \
            review.get("anatomy_ok") is not True or any(
            w in reason for w in ("haath", "hand", "finger",
                                  "ungli", "fused", "jude")):
        # detail_ok fail ka sabse aam kaaran bigde haath hi hai
        # (18 Dec asal photo) — sudhaar wahi pakka ghusega
        fixes.append(
            "anatomically correct hands with five natural fingers "
            "each, hands clearly separated and fully visible, "
            "no fused, extra or missing fingers")
    if review.get("photorealistic") is not True or \
            review.get("natural_appearance") is not True or any(
            w in reason for w in ("ai look", "airbrush", "painting",
                                  "cartoon", "waxy", "smooth")):
        fixes.append(
            "true real-life photograph, natural skin texture and "
            "pores, no airbrushed AI look, sharp realistic detail")
    if review.get("face_status") not in ("not_present", "uncropped"):
        fixes.append(
            "face fully inside the frame, uncropped, natural "
            "proportions and expression")
    if review.get("subject_match") is not True:
        fixes.append(
            "subject exactly as described, clearly visible: "
            + str(expected or "")[:160])
    return "; ".join(fixes)


def _run_photo_post(item, out_dir, env):
    """Cycle53 apply (Mercury draft + Muse 6 sudhaar, 16 Dec).

    Validation mehngi image generation se PEHLE: channel, caption
    (sirf asal lyric lines; title/caption/script/topic label kabhi nahi),
    seen_hashes malformed par fail-closed (sirf absent par []).
    Image/render fail par asal wajah barkarar, generic nahi.
    Render dry_run hi hai — posting yahan kabhi nahi."""
    channel = item.get("channel")
    if channel not in supabase_sync.CHANNEL_NAMES:
        return _blocked(f"photo_post channel galat/khaali: {channel!r}")
    # 18 Dec Rishabh aadesh: photo par 'Gaana reel — ...' jaisi
    # title/caption patti SAB HATAO. Overlay sirf asal lyric
    # lines ka hoga (ek baar); lyrics na hon toh saaf photo.
    # Title/caption/script/topic label kabhi photo par nahi.
    _lines = _photo_caption_lines(item)
    # Photo par 4 line ki seema hai; 6-8 line ke gaane ki
    # photo poori blocked hoti thi. Pehli 4 (hook) line andar,
    # baaki gaane ke video mein hain hi.
    caption = "\n".join(_lines[:4])
    if len(caption) > 500:
        return _blocked("photo_post lyric caption bahut lamba hai (>500)")
    if "_photo_post_seen_hashes" in item:
        seen = item.get("_photo_post_seen_hashes")
        if not isinstance(seen, list) or any(
                not isinstance(h, str) or not _HEX64_RE.match(h)
                for h in seen):
            return _blocked("photo_post seen_hashes malformed — "
                            "fail-closed, duplicate jaanch bina render band")
    else:
        seen = []
    prompt = (item.get("image_prompt") or item.get("prompt")
              or item.get("topic") or item.get("title") or "")
    if not isinstance(prompt, str) or not prompt.strip():
        return _blocked("photo_post image prompt khaali hai")
    from real_photo_rules import sanitize_banned_style as _sbs10b
    prompt = _sbs10b(prompt)
    # Guarantee2-B (Mercury audit): photo_post prompt mein channel
    # pehchan jaati hi nahi thi — teeno channel ek jaisi photo.
    # Channel recipe suffix prompt mein pakka ghusega (song line
    # photo par kind suffix pehle se jaata tha, ye raasta bacha tha).
    # 30 Dec jad: suffix fail ho toh pehle photo bina pehchan ke
    # chup-chaap ban jati thi. Pehchan na mile toh blocked, wajah
    # saaf — galat pehchan wali photo se rukna behtar hai.
    try:
        from quality_recipes import recipe_photo_suffix as _rps
        _suffix = _rps(channel=channel)
    except Exception as _rps_exc:
        return _blocked(
            f"photo_post channel pehchan suffix fail: {_rps_exc}")
    if _suffix and _suffix not in prompt:
        prompt = prompt.rstrip(" .") + ". " + _suffix

    # 18 Dec dusra aadesh: bigdi photo sirf rukni nahi —
    # wajah ke sudhaar ke saath regeneration, fir check, fir
    # gadbad ho toh fir regeneration. Hadd 3 koshish (quota
    # ke andar); hadd par wajah poori, chup-chaap rukna nahi.
    # Vision route hi mare toh regeneration nahi — nayi photo
    # bhi check nahi hogi, quota barbaad band, wajah saaf.
    _MAX_PHOTO_ATTEMPTS = 3
    _all_attempts = []
    _visual_reviews = []
    _attempt_prompt = str(prompt).strip()
    _regen_attempts = 0
    img = photo_path = image_route = image_model = None
    source_proof = None

    def _blocked_attempts(wajah):
        _blk = _blocked(wajah)
        _blk["attempts"] = list(_all_attempts)
        _blk["regeneration_attempts"] = _regen_attempts
        if _visual_reviews:
            _blk["visual_reviews"] = list(_visual_reviews)
        return _blk

    while True:
        _regen_attempts += 1
        _attempt_item = dict(item)
        _attempt_item["image_prompt"] = _attempt_prompt
        _rc0 = item.get("retry_count")
        _attempt_item["retry_count"] = (
            (_rc0 if isinstance(_rc0, int)
             and not isinstance(_rc0, bool) and _rc0 >= 0 else 0)
            + _regen_attempts - 1)
        _regen_review = None
        _regen_reason = ""
        img = _run_image(_attempt_item, out_dir, env)
        if not isinstance(img, dict) or img.get("generation_status") != "done":
            wajah = (img.get("generation_error") if isinstance(img, dict)
                     else None) or "image nahi bani"
            # Teesri trial: quota WAITING ko blocked banane se
            # auto-resume kabhi nahi hota tha. WAITING as-is aage.
            if isinstance(img, dict) and str(
                    img.get("generation_status") or "").upper(
                    ).startswith("WAITING"):
                _wait = _waiting(
                    str(img.get("generation_status")),
                    f"photo_post image wait: {wajah}")
                _wait["attempts"] = list(_all_attempts)
                _wait["regeneration_attempts"] = _regen_attempts
                return _wait
            return _blocked_attempts(f"photo_post image fail: {wajah}")
        photo_path = img.get("file")
        if not isinstance(photo_path, str) or not photo_path:
            return _blocked_attempts("photo_post image done par file missing")

        import gen_images
        image_route = img.get("image_route") or img.get("route")
        image_model = img.get("image_model")
        source_proof = img.get("image_route_proof")
        if (image_route not in ("cloudflare", "agnes", "pixabay")
                or image_route not in gen_images.PHOTO_QUALITY_ROUTES):
            return _blocked_attempts("photo_post provider proof missing/route not allowed")
        if not isinstance(image_model, str) or not image_model.strip():
            return _blocked_attempts("photo_post provider model proof missing")
        if (not isinstance(source_proof, dict)
                or source_proof.get("version") != 1
                or source_proof.get("verified") is not True
                or source_proof.get("source") != "generated"
                or source_proof.get("route") != image_route
                or source_proof.get("model") != image_model):
            return _blocked_attempts("photo_post provider provenance malformed")
        for _key in ("source_sha256", "prompt_sha256"):
            _value = source_proof.get(_key)
            if not isinstance(_value, str) or not _HEX64_RE.fullmatch(_value):
                return _blocked_attempts("photo_post provider provenance hash malformed")
        _expected_prompt_sha = hashlib.sha256(
            gen_images.scene_prompt(str(_attempt_prompt)).encode("utf-8")).hexdigest()
        if source_proof.get("prompt_sha256") != _expected_prompt_sha:
            return _blocked_attempts("photo_post prompt/provider proof mismatch")
        try:
            with open(photo_path, "rb") as _source_file:
                _source_raw = _source_file.read()
            _source_digest = hashlib.sha256(_source_raw).hexdigest()
            from PIL import Image as _SourceImage
            with _SourceImage.open(photo_path) as _source_image:
                _source_image.load()
                _actual_source_w, _actual_source_h = _source_image.size
            _source_bytes = source_proof.get("source_bytes")
            _source_w = source_proof.get("source_width")
            _source_h = source_proof.get("source_height")
            _seed = source_proof.get("seed")
            if (source_proof["source_sha256"] != _source_digest
                    or isinstance(_source_bytes, bool)
                    or not isinstance(_source_bytes, int)
                    or _source_bytes <= 0 or _source_bytes != len(_source_raw)
                    or isinstance(_source_w, bool)
                    or not isinstance(_source_w, int)
                    or _source_w < 512 or _source_w != _actual_source_w
                    or isinstance(_source_h, bool)
                    or not isinstance(_source_h, int)
                    or _source_h < 512 or _source_h != _actual_source_h
                    or isinstance(_seed, bool) or not isinstance(_seed, int)
                    or _seed < 0):
                return _blocked_attempts("photo_post source file/provenance mismatch")
        except Exception:
            return _blocked_attempts("photo_post source proof read/decode failed")

        # 18 Dec jad: photo_post par exact-image visual review chalta
        # hi nahi tha (sirf reel/song path mein tha) — bigde haath
        # wali photo Approval preview tak pahunch gayi. Snap/editing
        # photo par review lazmi, fail-closed, wajah poori.
        _visual_reviews = []
        if channel in ("snap", "editing"):
            import reel_factory as _rf
            _expected = (_lines[0] if _lines else str(_attempt_prompt).strip())
            # Producer PIL Image leta hai, file path nahi — path dene
            # par review-key hamesha fail hota (suite ne pakda).
            try:
                from PIL import Image as _ReviewImage
                with _ReviewImage.open(photo_path) as _ri:
                    _ri.load()
                    _review_img = _ri.convert("RGB")
            except Exception:
                return _blocked_attempts(
                    "photo_post visual review nahi hua — "
                    "photo decode fail")
            _reviews, _vr_wajah = _rf.produce_visual_reviews_detailed(
                [_review_img], [_expected], channel, env=env)
            if not _reviews:
                return _blocked_attempts(
                    "photo_post visual review nahi hua — "
                    + str(_vr_wajah or "wajah nahi mili"))
            _review = _reviews[0] if isinstance(_reviews, list) else {}
            if not isinstance(_review, dict) or any(
                    _review.get(_f) is not True for _f in
                    ("subject_match", "photorealistic", "detail_ok",
                     "natural_appearance", "anatomy_ok",
                     "text_free")) or \
                    _review.get("face_status") not in (
                        "not_present", "uncropped"):
                _regen_review = _review if isinstance(_review, dict) else {}
                _regen_reason = str(
                    _regen_review.get("reason") or "").strip()
            else:
                _visual_reviews = _reviews
        # Is koshish ki asal provider call quota mein gino
        _pa_list = [a for a in (img.get("photo_attempts") or [])
                    if isinstance(a, dict) and a.get("route")]
        if _pa_list:
            for _pa in _pa_list:
                _all_attempts.append(
                    {"route": _pa["route"], "try": _regen_attempts,
                     "ok": _pa.get("ok") is True})
        elif image_route:
            # Attempts list na mile toh bhi asal call gini jayegi
            _all_attempts.append(
                {"route": image_route, "try": _regen_attempts,
                 "ok": True})
        if _visual_reviews and _regen_review is None:
            for _vr in _visual_reviews:
                if isinstance(_vr, dict) and _vr.get("route"):
                    _all_attempts.append(
                        {"route": _vr["route"],
                         "try": _regen_attempts, "ok": True})
        if _regen_review is None:
            break
        # Bigdi photo: review bhi quota mein, wajah ke saath
        if _regen_review.get("route"):
            _all_attempts.append(
                {"route": _regen_review["route"],
                 "try": _regen_attempts, "ok": False})
        _visual_reviews = [_regen_review]
        if _regen_attempts >= _MAX_PHOTO_ATTEMPTS:
            return _blocked_attempts(
                "photo_post visual review fail — "
                f"{_regen_attempts}/{_MAX_PHOTO_ATTEMPTS} koshish "
                "ke baad bhi photo jaanch pass nahi, regeneration "
                "hadd aa gayi: "
                + (_regen_reason
                   or "subject/realism/detail/face jaanch"))
        _attempt_prompt = (
            str(prompt).strip() + ". Improvement from previous "
            "attempt: "
            + _photo_regen_improvement(
                _regen_review,
                _lines[0] if _lines else str(prompt).strip()))

    import channel_formats
    rendered = channel_formats.render_photo_post(
        photo_path=photo_path, caption=caption, channel=channel,
        output_dir=out_dir, source_prompt=_attempt_prompt,
        seen_hashes=list(seen))
    # Lambi line 4-line safe zone mein na aaye toh kam line se
    # dobara render (gate wahi, sirf caption chhota) — ek lambi
    # line poori photo na roke.
    _cap_lines = [ln for ln in caption.split("\n") if ln.strip()]
    while (isinstance(rendered, dict)
           and rendered.get("status") != "ok"
           and "4 line" in str(rendered.get("reason") or "")
           and len(_cap_lines) > 1):
        _cap_lines = _cap_lines[:max(1, len(_cap_lines) // 2)]
        rendered = channel_formats.render_photo_post(
            photo_path=photo_path, caption="\n".join(_cap_lines),
            channel=channel, output_dir=out_dir,
            source_prompt=prompt, seen_hashes=list(seen))
    if not isinstance(rendered, dict) or rendered.get("status") != "ok":
        wajah = (rendered.get("reason") if isinstance(rendered, dict)
                 else None) or "render reject"
        return _blocked(f"photo_post render fail: {wajah}")
    out_path = rendered.get("output_path")
    novelty = rendered.get("novelty_hash")
    if not isinstance(novelty, str) or not _HEX64_RE.match(novelty):
        return _blocked("photo_post novelty_hash galat/missing — done band")
    if not isinstance(out_path, str) or not out_path:
        return _blocked("photo_post output_path missing — done band")
    _caption_lines = rendered.get("caption_lines") or []
    if (not isinstance(_caption_lines, list)
            or len(_caption_lines) > 4):
        return _blocked("photo_post lyric/caption line proof malformed")
    try:
        _caption_lines_sha = supabase_sync.photo_caption_lines_sha256(
            _caption_lines)
    except ValueError:
        return _blocked("photo_post lyric/caption line proof malformed")
    try:
        with open(out_path, "rb") as _rendered_file:
            _rendered_data = _rendered_file.read()
        _rendered_sha = hashlib.sha256(_rendered_data).hexdigest()
        from PIL import Image as _PILImage
        with _PILImage.open(out_path) as _rendered_image:
            _rendered_image.load()
            _rendered_width, _rendered_height = _rendered_image.size
            _pixel_sha = hashlib.sha256(
                _rendered_image.convert("RGB").tobytes()).hexdigest()
    except Exception:
        return _blocked("photo_post final proof read/decode failed")
    _expected_dimensions = tuple(channel_formats.PHOTO_POST_DIMENSIONS)
    if (_rendered_sha != novelty or len(_rendered_data) <= 0
            or (_rendered_width, _rendered_height) != _expected_dimensions):
        return _blocked(
            "photo_post rendered bytes/hash/dimensions mismatch before embedding")

    _proof_created_at = datetime.datetime.now(
        datetime.timezone.utc).isoformat(timespec="seconds")
    _embedded_evidence = {
        "schema": "channel-manager.photo-evidence.v1",
        "version": 1,
        "verified": True,
        "source": "generated",
        "route": image_route,
        "model": image_model,
        "source_sha256": source_proof["source_sha256"],
        "source_bytes": source_proof["source_bytes"],
        "source_width": source_proof["source_width"],
        "source_height": source_proof["source_height"],
        "prompt_sha256": source_proof["prompt_sha256"],
        "seed": source_proof["seed"],
        "rendered_sha256": _rendered_sha,
        "rendered_bytes": len(_rendered_data),
        "pixel_sha256": _pixel_sha,
        "final_width": _rendered_width,
        "final_height": _rendered_height,
        "caption_line_count": len(_caption_lines),
        "caption_lines": _caption_lines,
        "caption_lines_sha256": _caption_lines_sha,
        "created_at": _proof_created_at,
    }
    _tmp_path = None
    try:
        _embedded_data = channel_formats.embed_photo_evidence_jpeg(
            _rendered_data, _embedded_evidence)
        _fd, _tmp_path = tempfile.mkstemp(
            dir=os.path.dirname(out_path), prefix=".photo-proof-",
            suffix=".jpg")
        with os.fdopen(_fd, "wb") as _proof_file:
            _proof_file.write(_embedded_data)
        os.replace(_tmp_path, out_path)
        _tmp_path = None
        with open(out_path, "rb") as _final_file:
            _final_data = _final_file.read()
        if (channel_formats.read_photo_evidence_jpeg(_final_data)
                != _embedded_evidence
                or hashlib.sha256(
                    channel_formats.strip_photo_evidence_jpeg(_final_data)
                ).hexdigest() != _rendered_sha):
            return _blocked("photo_post embedded evidence read-back mismatch")
        with _PILImage.open(out_path) as _final_image:
            _final_image.load()
            _final_width, _final_height = _final_image.size
            _final_pixel_sha = hashlib.sha256(
                _final_image.convert("RGB").tobytes()).hexdigest()
        _final_sha = hashlib.sha256(_final_data).hexdigest()
        _final_bytes = len(_final_data)
    except Exception as exc:
        if _tmp_path:
            try:
                os.unlink(_tmp_path)
            except OSError:
                pass  # C49:CLEANUP
        return _blocked(
            f"photo_post evidence embed/read-back failed: {type(exc).__name__}")
    if (_final_bytes <= 0
            or (_final_width, _final_height) != _expected_dimensions
            or _final_pixel_sha != _pixel_sha):
        return _blocked("photo_post embedded file pixels/dimensions mismatch")
    _route_proof = {
        **source_proof,
        "version": 1, "verified": True, "source": "generated",
        "route": image_route, "model": image_model,
        "final_sha256": _final_sha, "final_bytes": _final_bytes,
        "final_width": _final_width, "final_height": _final_height,
        "caption_line_count": len(_caption_lines),
        "caption_lines_sha256": _caption_lines_sha,
        "created_at": _proof_created_at,
    }
    return _done(out_path, os.path.basename(out_path),
                 {"novelty_hash": novelty, "route": "photo_post",
                  "image_route": image_route, "image_model": image_model,
                  "image_route_proof": _route_proof,
                  "photo_route": image_route, "photo_model": image_model,
                  "photo_sha256": _final_sha, "photo_bytes": _final_bytes,
                  "photo_width": _final_width, "photo_height": _final_height,
                  "photo_attempts": [
                      a for a in _all_attempts
                      if a.get("route") in ("cloudflare",
                                             "agnes", "pixabay")],
                  "attempts": list(_all_attempts),
                  "regeneration_attempts": _regen_attempts,
                  "dry_run": True,
                  "dimensions": rendered.get("dimensions"),
                  "contrast_ratio": rendered.get("contrast_ratio"),
                  "caption_lines": _caption_lines,
                  "visual_reviews": _visual_reviews})


# ---------------- thumbnail: FLUX bg + Pillow text ----------------

def _flux_bg(prompt, out_dir, env, seed=42, item=None):
    """1280x720 asal-photo background, sirf photo-quality route
    (sirf Cloudflare FLUX). Painting draft route yahan bhi band.
    Wapas (path, route) ya (None, wajah)."""
    # Validate and normalize inputs. os.environ Mapping hai,
    # dict nahi — pehle yahi jaanch Cloudflare key gayab kar
    # deti thi (nightly #43: preflight OK, thumbnail FLUX band).
    if env is None:
        env = {}
    elif hasattr(env, "keys"):
        env = dict(env)
    else:
        env = {}

    # Empty/blank/None or non-string prompt -> no route call
    if prompt is None or not isinstance(prompt, str) or not prompt.strip():
        return None, "prompt empty or invalid"

    # seed must be a non-bool int
    if isinstance(seed, bool) or not isinstance(seed, int):
        seed = 42

    # Redaction helper
    def redact_text(text):
        s = supabase_sync.redact(str(text), env)
        for k, v in env.items():
            if isinstance(v, str) and len(v) >= 8:
                s = s.replace(v, "[REDACTED]")
        return s

    has_cf = bool((env.get("CLOUDFLARE_ACCOUNT_ID")
                   or env.get("CF_ACCOUNT_ID"))
                  and (env.get("CLOUDFLARE_API_TOKEN")
                       or env.get("CF_API_TOKEN")))
    has_agnes = bool((env.get("AGNES_API_KEY") or "").strip())
    has_pixabay = bool((env.get("PIXABAY_API_KEY") or "").strip())
    if not has_cf and not has_agnes and not has_pixabay:
        return None, ("photo key nahi hai (CLOUDFLARE ya "
                      "AGNES_API_KEY GitHub Secret)")

    import gen_images
    errors = []

    def detect_ext(data):
        if data.startswith(b'\xff\xd8\xff'):
            return 'jpg'
        if data.startswith(b'\x89PNG\r\n\x1a\n'):
            return 'png'
        if len(data) > 12 and data.startswith(b'RIFF') and data[8:12] == b'WEBP':
            return 'webp'
        return None

    for name, fn in _ordered_photo_routes(item, gen_images.ROUTES):
        if name not in gen_images.PHOTO_QUALITY_ROUTES:
            continue
        if name == "cloudflare" and not has_cf:
            continue
        if name == "agnes" and not has_agnes:
            continue
        if name == "pixabay" and not has_pixabay:
            continue
        try:
            if name == "cloudflare":
                gen_images._last_cf_model = ""
            data = fn(gen_images.scene_prompt(prompt),
                      w=1024, h=576, seed=seed)
            if name == "cloudflare" and \
                    gen_images._last_cf_model != gen_images.CF_PHOTO_MODEL:
                raise RuntimeError("Cloudflare FLUX.2 model proof missing")
            if not isinstance(data, (bytes, bytearray)):
                raise RuntimeError(f"image data type unexpected: {type(data).__name__}")
            if len(data) < 5000:
                raise RuntimeError(f"image too small ({len(data)} bytes)")
            if not gen_images._is_image(bytes(data)):
                raise RuntimeError("not a valid image magic")

            ext = detect_ext(bytes(data))
            if not ext:
                raise RuntimeError("unknown image format")

            from io import BytesIO
            from PIL import Image
            try:
                img = Image.open(BytesIO(bytes(data)))
                # Force full decode to catch truncated/corrupt data
                img.load()
                w, h = img.size
                if w <= h or w < 640 or h < 360:
                    raise RuntimeError(f"dimensions {w}x{h} not landscape bg")
                aspect = w / h
                ideal = 16 / 9
                # Agnes 2.1 landscape 1024x768 (4:3) chhoot --
                # warna 2.5 mare toh thumbnail bg kabhi nahi.
                if (w, h) != (1024, 768) and \
                        abs(aspect - ideal) / ideal > 0.1:
                    raise RuntimeError(f"aspect ratio {aspect:.3f} not ~16:9")
            except Exception as e:
                raise RuntimeError(f"image decode/dimension failed: {e}")

            os.makedirs(out_dir, exist_ok=True)
            path = os.path.join(out_dir, f"thumb-bg.{ext}")
            tmp_path = path + ".tmp"
            with open(tmp_path, "wb") as f:
                f.write(bytes(data))
            os.replace(tmp_path, path)
            return path, name
        except Exception as e:  # noqa: BLE001
            errors.append(redact_text(f"{name}: {e}"))

    return None, "FLUX route fail: " + " | ".join(errors)


def _run_thumbnail(item, out_dir, env):
    import os, supabase_sync
    import gen_images  # Copilot background proof yahi padhta hai
    channel = item.get('channel')
    if channel not in supabase_sync.CHANNEL_NAMES:
        return _blocked(f"channel galat/khaali: {channel!r} — snap fallback band")
    
    # normalize and strip title
    title = str(item.get('thumbnail_title') or item.get('hook_line') or item.get('title') or item.get('topic') or '').strip()
    suffix = f" | {supabase_sync.CHANNEL_NAMES[channel]}"
    if title.endswith(suffix):
        title = title[:-len(suffix)].strip()
    if not title:
        return _blocked("thumbnail title khaali hai — thumbnail_title/hook_line/title do")
    
    bg_path = item.get('bg_path') or item.get('background_path') or None
    bg_route = None
    bg_note = None
    require_flux = item.get('require_flux', False)
    
    if bg_path:
        if not os.path.isfile(bg_path):
            return _blocked(f"bg file missing: {bg_path}")
        try:
            from PIL import Image
            with Image.open(bg_path) as im:
                im.verify()
        except Exception as e:
            return _blocked(f"bg corrupt: {bg_path} - {e}")
        bg_route = "asal-screenshot"
    else:
        # Rishabh 16 Dec 11:45: FrameWala par AI photo chalegi (usi
        # par asal edit filter); RamTech par asal screenshot ya
        # labeled concept demo, AI background ka jhootha daava nahi.
        if channel in ('snap', 'editing'):
            from real_photo_rules import sanitize_banned_style as _sbs10c
            scene = _sbs10c(str(item.get('image_prompt')
                                or item.get('topic') or title))
            try:
                import hashlib as _hl
                _seed = int(_hl.sha256(str(
                    item.get("id") or title).encode()).hexdigest()[:8],
                    16) % 100000
                bg_path, route_or_err = _flux_bg(
                    scene, out_dir, env, seed=_seed, item=item)
            except Exception as e:
                return _blocked(f"flux bg failed: {e}")
            if bg_path:
                bg_route = f"{route_or_err}-flux"
            else:
                bg_note = route_or_err
                if require_flux:
                    return _blocked('FLUX thumbnail maanga tha par bg nahi bana: ' + bg_note)
                # Teesri trial: snap/editing par bina asal photo
                # Pillow-only thumbnail Approval-ready nahi hoga
                # (preview-only + saaf wajah), nightly poster
                # raasta band nahi hoga.
                bg_note = (str(bg_note) + " -- bina asal photo "
                           "thumbnail sirf preview hai, "
                           "Approval-ready nahi")
        else:
            bg_note = f"{supabase_sync.CHANNEL_NAMES[channel]} par AI background niyam se band hai, asal screenshot bolkar nahi chalega — bg_path mein asal screenshot do toh variant C usi par banega, warna concept demo label wala visual chalega"
    
    os.makedirs(out_dir, exist_ok=True)
    
    try:
        import thumbnail_engine
        variants = thumbnail_engine.ab_variants(title, channel, out_dir, bg_image=bg_path)
    except Exception as e:
        return _blocked(f"ab_variants: {type(e).__name__}: {e}"[:300])
    
    if not isinstance(variants, list) or not variants:
        return _blocked("empty variants list")
    
    import math
    seen = set()
    _seen_sha = set()
    clean = []
    from PIL import Image
    for i, var in enumerate(variants):
        if not isinstance(var, dict):
            return _blocked(f"variant {i} not dict")
        v = var.get('variant')
        if v not in ('A','B','C') or v in seen:
            return _blocked(f"variant {v} invalid/dup")
        seen.add(v)
        p = var.get('path')
        if not p or not isinstance(p, str) or not os.path.isfile(p) or os.path.getsize(p) == 0:
            return _blocked(f"{v}: path invalid")
        try:
            with Image.open(p) as im:
                im.verify()
            with Image.open(p) as im:
                if im.format != 'PNG' or im.size != (1280, 720):
                    return _blocked(f"{v}: not 1280x720 PNG")
        except Exception:
            return _blocked(f"{v}: PIL decode fail")
        b = var.get('bytes')
        if isinstance(b, bool) or not isinstance(b, int) or b != os.path.getsize(p):
            return _blocked(f"{v}: bytes mismatch")
        c = var.get('contrast_text_bg')
        if isinstance(c, bool) or not isinstance(c, (int, float)) or not (c >= 4.5 and math.isfinite(c)):
            return _blocked(f"{v}: contrast bad (<4.5)")
        fs = var.get('font_size')
        if isinstance(fs, bool) or not isinstance(fs, (int, float)) or not math.isfinite(fs) or fs < 44:
            return _blocked(f"{v}: font_size chhota/galat")
        ln = var.get('lines')
        n_lines = len(ln) if isinstance(ln, list) else ln
        if isinstance(n_lines, bool) or not isinstance(n_lines, int) or not (1 <= n_lines <= 4):
            return _blocked(f"{v}: lines 1-4 nahi hain")
        html_p = var.get('html') or var.get('html_path')
        if not isinstance(html_p, str) or not os.path.isfile(html_p) or os.path.getsize(html_p) == 0:
            return _blocked(f"{v}: html artifact missing")
        import hashlib as _hl
        _sha = _hl.sha256()
        with open(p, 'rb') as _fh:
            for _chunk in iter(lambda: _fh.read(1 << 20), b''):
                _sha.update(_chunk)
        if _sha.hexdigest() in _seen_sha:
            return _blocked(f"{v}: duplicate variant file (same sha256)")
        _seen_sha.add(_sha.hexdigest())
        sz = var.get('safe_zone')
        if not isinstance(sz, dict) or sz.get('ok') is not True:
            return _blocked(f"{v}: safe_zone bad")
        clean.append({'variant': v, 'artifact': os.path.basename(p), 'bytes': b, 'contrast': c, '_path': p, '_sha': _sha.hexdigest()})
    
    if bg_path and 'C' not in seen:
        return _blocked("bg used but no variant C")
    
    main = 'C' if 'C' in seen else clean[0]['variant']
    main_entry = next(x for x in clean if x['variant'] == main)
    main_full_path = main_entry['_path']
    main_artifact = main_entry['artifact']
    # batch28: har variant ka path+sha256 result mein — novelty gate
    # sirf main nahi, A/B/C sab check+register karega, warna unselected
    # variant kal main bankar repeat gate se nikal jayega.
    public_variants = [{'variant': x['variant'], 'artifact': x['artifact'], 'bytes': x['bytes'], 'contrast': x['contrast'], 'path': x['_path'], 'sha256': x['_sha']} for x in clean]
    route = f"{bg_route}+thumbnail-engine" if bg_route else "pillow-thumbnail-engine (FLUX nahi chala)"
    note = f"thumbnail {main} variant, kul {len(clean)} A/B/C artifact mein"
    if bg_note:
        note += "; " + bg_note
    return _done(main_full_path, main_artifact, {
        'route': route,
        'generation_note': note,
        'thumbnail_variants': public_variants,
        # bg_route 'cloudflare-flux' banta hai, sirf 'cloudflare'
        # nahi — Copilot proof yahi khaali reh jata tha
        'background_provider': (
            'cloudflare-workers-ai'
            if bg_route == 'cloudflare-flux'
            else 'agnes-ai' if bg_route == 'agnes-flux'
            else bg_route),
        'background_model': (
            gen_images.CF_PHOTO_MODEL
            if bg_route == 'cloudflare-flux'
            else getattr(gen_images.agnes, "_provenance_model",
                         gen_images.AGNES_PHOTO_MODEL)
            if bg_route == 'agnes-flux' else ''),
        # Teesri trial: bina asal photo snap/editing thumbnail
        # preview-only, Approval-ready kabhi nahi.
        'preview_only': bool(
            channel in ('snap', 'editing') and not bg_path),
        'ready_blocked_wajah': (
            'thumbnail asal photo bg nahi bana -- sirf preview'
            if channel in ('snap', 'editing') and not bg_path
            else ''),
    })


def make_prompt_thumbnail(prompt, out_dir, env=None, uploader=None):
    """Nightly prompt ke liye thumbnail (queue job ke bina bhi asal
    wiring): wahi _run_thumbnail, phir uploader mile toh signed URL.
    Wapas {thumbnail_url, route, note, artifact} — URL na bane toh
    khaali + wajah, jhootha URL nahi."""
    # Normalize env: None -> os.environ; Mapping (os.environ)
    # -> dict, warna Cloudflare key gayab (nightly #43 jad).
    if env is None:
        env = dict(os.environ)
    elif hasattr(env, "keys"):
        env = dict(env)
    else:
        env = {}

    # Local redaction (env now guaranteed dict)
    def redact_text(text):
        s = supabase_sync.redact(str(text), env)
        for k, v in env.items():
            if isinstance(v, str) and len(v) >= 8:
                s = s.replace(v, "[REDACTED]")
        return s

    if not isinstance(prompt, dict):
        reason = "prompt is not a dict"
        return {
            "channel": "",
            "generation_status": "blocked",
            "route": "",
            "note": reason,
            "artifact": "",
            "thumbnail_url": ""
        }

    item = {
        "id": f"nightly-thumb-{prompt.get('channel') or 'snap'}",
        "channel": prompt.get("channel"),
        "thumbnail_title": prompt.get("hook_line") or prompt.get("topic") or "",
        "topic": prompt.get("topic") or "",
        "image_prompt": prompt.get("image_prompt") or prompt.get("topic") or ""
    }
    channel = item["channel"] if isinstance(item["channel"], str) else ''

    try:
        result = _run_thumbnail(item, out_dir, env)
    except Exception as e:  # noqa: BLE001
        return {
            "channel": channel,
            "generation_status": "blocked",
            "route": "",
            "note": redact_text(f"_run_thumbnail failed: {e}"),
            "artifact": "",
            "thumbnail_url": ""
        }

    # Validate _run_thumbnail result
    if not isinstance(result, dict) or "generation_status" not in result:
        note = "_run_thumbnail returned invalid result"
        if not isinstance(result, dict):
            note += f" (type {type(result).__name__})"
        else:
            note += " (missing generation_status)"
        return {
            "channel": channel,
            "generation_status": "blocked",
            "route": "",
            "note": redact_text(note),
            "artifact": "",
            "thumbnail_url": ""
        }

    out = {
        "channel": channel,
        "generation_status": result["generation_status"],
        "route": result.get("route") or "",
        "note": result.get("generation_note") or result.get("generation_error") or "",
        "artifact": result.get("artifact") or "",
        "thumbnail_url": ""
    }
    if out["note"]:
        out["note"] = redact_text(out["note"])

    if result.get("preview_only") is True:
        out["note"] += "; preview-only thumbnail — URL post par nahi lagega"
    elif result["generation_status"] == "done" and uploader and result.get("file"):
        object_path = f"thumbnails/{channel}/{os.path.basename(result['file'])}"
        try:
            up = uploader(result["file"], object_path)
        except Exception as e:  # noqa: BLE001
            up = {"error": redact_text(str(e))}

        if not isinstance(up, dict):
            out["note"] += f"; uploader returned non-dict: {type(up).__name__}"
        else:
            url = up.get("url")
            if isinstance(url, str) and url.strip().startswith("https://"):
                out["thumbnail_url"] = url.strip()
            else:
                err = up.get("error") or "URL missing/invalid"
                out["note"] += f"; URL nahi bana ({redact_text(err)}) — file artifact mein hai"

    return out


def _ensure_ramtech_concept_fields(item):
    """Run #78 jad: purana/carry item bina concept field ke gate par
    HOLD ho jata tha, generation kabhi shuru hi nahi hoti thi.
    Generation ke samay hi lazmi field bharo: topic se parse, warna
    rotation se pakka chunaav (id hash, har baar wahi). Visual par
    asal "CONCEPT DEMO" label reel_factory lagata hai — ye jhootha
    screenshot daava nahi hai. Asal screenshot ho toh haath mat lagao.
    """
    if not isinstance(item, dict):
        return item
    if item.get("screenshot") or item.get("screen_record"):
        return item
    # B26: directory mein asal screenshot ho toh concept label
    # nahi chipkega (field khaali hone par bhi).
    _shot_dir = os.environ.get("RAMTECH_SCREENSHOTS_DIR") or ""
    if _shot_dir and os.path.isdir(_shot_dir):
        try:
            if any(f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
                   for f in os.listdir(_shot_dir)):
                item.pop("concept_label", None)
                item.pop("concept_only", None)
                item["visual_source"] = "asal-screenshot"
                return item
        except OSError:
            pass  # C49:STAT-GUARD
    def _has(k):
        return isinstance(item.get(k), str) and item[k].strip()
    if not all(_has(k) for k in ("occupation", "service", "problem")):
        topic = str(item.get("topic") or item.get("title") or "")
        m = re.match(r"\s*(.+?) ke liye (.+?)\s*[—-]\s*problem:\s*(.+)",
                     topic)
        if m:
            item.setdefault("occupation", m.group(1).strip())
            item.setdefault("service", m.group(2).strip())
            item.setdefault("problem", m.group(3).strip())
            for k, v in zip(("occupation", "service", "problem"),
                            m.groups()):
                if not _has(k):
                    item[k] = v.strip()
    if not all(_has(k) for k in ("occupation", "service", "problem")):
        try:
            import weekly_queue as _wq
            rot = _wq.RAMTECH_ROTATION
            idx = int(hashlib.sha256(
                str(item.get("id") or topic).encode()).hexdigest()[:8],
                16) % len(rot)
            occ, svc, prob = rot[idx]
        except Exception:
            occ, svc, prob = ("chhota business", "website",
                              "customer online dhoondhta hai par "
                              "business dikhta nahi")
        for k, v in (("occupation", occ), ("service", svc),
                     ("problem", prob)):
            if not _has(k):
                item[k] = v
    item["concept_label"] = "concept demo"
    item["visual_source"] = "concept_demo"
    item["concept_only"] = True
    return item

def _run_reel(item, out_dir, env):
    # B5: topic/format crash ke BAAD nahi, pehle sanitize.
    try:
        from real_photo_rules import sanitize_banned_style as _sbs
        for _k in ("topic", "format_label", "image_prompt"):
            if isinstance(item.get(_k), str) and item[_k].strip():
                item[_k] = _sbs(item[_k])
    except Exception:
        pass  # C49:OPTIONAL-IMPORT
    import reel_factory as rf
    import song_video
    from media_probe import probe_media

    def _redact(s):
        try:
            s = str(s)
        except Exception:
            return ""
        s = re.sub(r'(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+', r'\1***', s)
        s = re.sub(r'(?i)(api_key\s*=\s*)[^&\s]+', r'\1***', s)
        s = re.sub(r'(?i)(token\s*=\s*)[^&\s]+', r'\1***', s)
        s = re.sub(r'(?i)(password\s*=\s*)[^&\s]+', r'\1***', s)
        s = re.sub(r'(?i)(secret\s*=\s*)[^&\s]+', r'\1***', s)
        # Nightly #40: 300 cap par asal producer wajah (reasons
        # ke aakhir mein) hamesha kat jaati thi, sirf generic
        # 'visual review missing' dikhta tha. Cap bada, wajah
        # neeche sabse pehle bhi rakhi hai.
        # 17 Dec: 1200 bhi chhota tha — producer wajah akeli
        # badi jaati hai, join cap usse bada rakho warna wajah
        # phir kategi. Copilot audit: wajah cap 60000 hai, join
        # cap usse bhi bada taaki har route ki wajah poori dikhe.
        return s[:64000]

    def _safe_err(e):
        try:
            return _redact(str(e))
        except Exception:
            return "unknown error"

    def _safe_join(lst, fallback="unknown"):
        if lst is None:
            return fallback
        if not isinstance(lst, list):
            return _redact(str(lst))
        parts = []
        for x in lst:
            if x is None:
                continue
            if not isinstance(x, str):
                try:
                    x = str(x)
                except Exception:
                    x = ""
            if x.strip():
                parts.append(x.strip())
        return _redact("; ".join(parts)) if parts else fallback

    if not isinstance(item, dict):
        return _blocked("item dict nahi hai")

    channel = item.get("channel")
    if channel not in supabase_sync.CHANNEL_NAMES:
        return _blocked(f"channel galat/khaali: {channel!r} — snap fallback band")

    kind = str(item.get("reel_kind") or "").strip().lower()
    _legacy = str(item.get("kind") or "").strip().lower()
    if _legacy in ("comedy", "bakchodi"):
        kind = "bakchodi"  # comedy seed shayari bankar awaaz gate par rukta tha
    elif kind in ("", "reel", "reels", "comedy"):
        if _legacy in ("comedy", "bakchodi", "shayari"):
            kind = _legacy
    if kind == "comedy":
        kind = "bakchodi"  # run57: comedy shayari bankar fail hota tha
    if str(item.get("generation_kind") or "").lower() in ("song_reel", "song_video", "gaana_video"):
        kind = "song"
    if kind not in _REEL_KINDS:
        kind = _CHANNEL_KIND[channel]

    # 1 Jan: koi script line-count cap nahi — shayari/reel/bakchodi/song
    # sab ki poori script job tak jaati hai.
    lines = _lines(item, limit=None)

    raw_id = item.get("id") or "queued-reel"
    if not isinstance(raw_id, str):
        raw_id = str(raw_id) if raw_id is not None else ""
    job_id = re.sub(r'[^A-Za-z0-9_-]', '_', raw_id)[:80] or "queued-reel"

    vh = item.get("variety_history")
    if not isinstance(vh, list):
        vh = []
    topic = item.get("topic") or item.get("title") or ""
    if not isinstance(topic, str):
        topic = ""

    # WP1: snap history renderer job tak jaaye (type-safe copy)
    _sh = item.get("snap_history")
    snap_history = [dict(x) for x in _sh if isinstance(x, dict)] \
        if isinstance(_sh, list) else []

    job = {"id": job_id, "channel": channel, "kind": kind,
           "lines": lines or None, "topic": topic, "variety_history": vh,
           "snap_history": snap_history}
    # Rishabh 16 Dec 11:45: FrameWala format / RamTech occupation-
    # service-problem rotation renderer tak jaaye, raste mein na ruke.
    for _k in ("format", "format_label", "occupation", "service",
               "problem", "visual_source", "concept_label",
               "concept_only", "ai_photo_path", "retry_count",
               "scene_diversity", "scene_signature",
               "novelty_variation", "_force_regen_photo",
               "_regen_line_ids",
               "_photo_seed_salt", "bgm_nonce", "bed_mood",
               "_novelty_regen", "_bgm_avoid_entries",
               "quality_directives", "quality_next_action",
               "owner_feedback"):
        if item.get(_k) is not None:
            job[_k] = item.get(_k)
    if channel == "editing" and job.get("format") in rf.FRAMEWALA_FORMAT_LINES:
        effect_ledger = item.get("effect_ledger")
        if effect_ledger is None:
            effect_ledger = []
        if not isinstance(effect_ledger, list):
            return _blocked("FrameWala effect ledger malformed")
        try:
            import effect_registry as _er
            job["rendered_effect"] = _er.pick_rendered_effect(
                {"effectCooldownLedger": effect_ledger},
                job["format"], seed=job_id)
        except Exception as e:
            return _blocked(
                "FrameWala rendered-effect selection failed: "
                + _safe_err(e))
    # blocked-path: retry par purana snap_plan seed (sirf snap)
    if channel == "snap" and isinstance(item.get("snap_plan"), dict):
        job["snap_plan"] = dict(item["snap_plan"])

    # Generation-first (16 Dec): weekly seed ka placeholder script
    # ("SEED PENDING ...") kabhi render nahi hoga. Lines khaali karo
    # taaki script_lines topic se asal script banaye (dynamic engine);
    # topic seed ke saath aata hai (weekly_queue._SEED_TOPICS).
    if kind != "song" and (item.get("seed_placeholder") is True or
                           any(ln.startswith("SEED PENDING")
                               for ln in lines)):
        lines = []
        job["lines"] = None
        if not job["topic"] or job["topic"].startswith("[Seed]"):
            job["topic"] = str(item.get("topic") or "").strip()

    # WP4: RamTech gate direct _run_reel par bhi (sirf queue par nahi)
    if channel == "ramtech":
        try:
            import ramtech_p0 as _rp
            _ensure_ramtech_concept_fields(item)
            _g = _rp.gate(item)
        except Exception as e:
            return _blocked("ramtech P0 gate error: " + _safe_err(e))
        if not (isinstance(_g, dict) and _g.get("ok") is True):
            _why = _g.get("wajah") if isinstance(_g, dict) else \
                "ramtech P0 gate blocked"
            if isinstance(_g, dict) and _g.get("status") == "hold":
                return _waiting("WAITING_FOR_MEDIA_REVIEW",
                                _safe_join([_why],
                                fallback="ramtech concept HOLD"))
            return _blocked(_safe_join([_why],
                            fallback="ramtech P0 gate blocked"))

    # hook dict -> script_lines ko asal hook line string
    _hook = item.get("_hook") if isinstance(item.get("_hook"), dict) else None
    _hook_line = item.get("hook_line")
    hook_text = None
    if _hook and isinstance(_hook.get("hook_line"), str) \
            and _hook["hook_line"].strip():
        hook_text = _hook["hook_line"].strip()
    elif isinstance(_hook_line, str) and _hook_line.strip():
        hook_text = _hook_line.strip()

    # WP1: snap par lines pehle se hon tab bhi script_lines chale
    # taaki snap_plan bane aur history ka istemal ho
    if channel == "snap" and lines:
        try:
            res = rf.script_lines(job, history=item.get("_prompt_history"),
                                  hook=hook_text)
        except Exception as e:
            return _with_snap_plan(
                _blocked("script_lines crash: " + _safe_err(e)), job)
        if not isinstance(res, (tuple, list)) or len(res) != 2:
            return _with_snap_plan(
                _blocked("script_lines malformed return"), job)
        lines = res[0]
        job["lines"] = lines

    audio_path = None

    if kind == "song":
        # Run #81 jad: vocal fail par koshish 1/3 par hi run ruk
        # jata tha, baaki koshish agle nightly par dhakel di
        # jaati thi — generation usi run mein kabhi poora nahi
        # hota tha. Ab 3 koshish USI run mein, har fail par
        # escalation recipe (chorus/sparse/duration/seed) asal
        # mein badal kar. Kul seema wahi 3 (+ kul 9), gate wahi.
        _base_lines = list(lines)
        _item_try = dict(item)
        _voc = None
        song = None
        _song_attempt_log = []
        _lyr_sha_base = hashlib.sha256(
            "\n".join(str(x) for x in _base_lines).encode(
                "utf-8")).hexdigest()
        # Best-of-3 ranking (26 Dec, run #86 ke baad): pehle
        # pass, phir kam missing line, phir lyric score.
        # Sirf score dekhne se woh koshish jeet jati thi jo
        # coverage se sabse door thi; escalation pehli koshish
        # se bura bhi kar sakta hai (run #83), isliye best hi
        # aakhiri wajah/file hoga, aakhiri wala nahi.
        _best = {"rank": None, "score": -1.0, "voc": None,
                 "file": None}
        # Guarantee-C: best-of-6 fail par usi run escalation batch
        # (3 take, badli recipe) — pehle ek batch fail = poori raat
        # khatm, escalation agle run par dhakel di jati thi.
        _esc_batch_done = False
        _repair_done = False
        _env_try = env
        # Guarantee3-route: har try (best-of batch + escalation)
        # ki asal provider call ginati jod kar job par rakho —
        # pehle sirf aakhiri try ke attempts bachte the, ledger
        # kabhi zyada kabhi kam ginata tha.
        _song_provider_calls = {}
        job["song_escalation_batch"] = {"tried": False, "wajah": ""}
        for _song_try in range(4):
            lines = list(_base_lines)
            try:
                song = _run_song(_item_try, out_dir, _env_try)
            except Exception as e:
                return _with_snap_plan(
                    _blocked("song runner crash: " + _safe_err(e)), job)
            if not isinstance(song, dict) or "generation_status" not in song:
                return _with_snap_plan(_blocked(
                    "song runner returned non-dict / no status"), job)
            _pc = song.get("provider_calls")
            if isinstance(_pc, dict):
                for _r, _n in _pc.items():
                    if _r in ("kaggle", "hf_zerogpu") \
                            and isinstance(_n, int) \
                            and not isinstance(_n, bool) and _n > 0:
                        _song_provider_calls[_r] = \
                            _song_provider_calls.get(_r, 0) + _n
            job["provider_calls"] = dict(_song_provider_calls)
            if song["generation_status"] != "done":
                _out_song = dict(song)
                _out_song["provider_calls"] = dict(
                    _song_provider_calls)
                return _with_snap_plan(_out_song, job)
            _takes_in = song.get("takes") if isinstance(
                song.get("takes"), list) else None
            _cands = []
            if _takes_in:
                for _t in _takes_in:
                    if (isinstance(_t, dict)
                            and isinstance(_t.get("file"), str)
                            and os.path.isfile(_t["file"])
                            and os.path.getsize(_t["file"]) > 0):
                        _cands.append(_t)
            f = song.get("file")
            if not _cands and isinstance(f, str) \
                    and os.path.isfile(f) and os.path.getsize(f) > 0:
                _cands = [song]
            if not _cands:
                return _with_snap_plan(
                    _blocked("song done par file missing/empty"), job)
            audio_path = _cands[0].get("file")
            if not lines:
                lines = _lines(item, limit=None)
            if song.get("chorus_repeat") is True:
                import song_factory as _sf11
                lines = _sf11.sung_lines(lines, chorus_repeat=True)
            job["lines"] = lines
            _round = {"rank": None, "voc": None, "file": None,
                      "song": song, "score": -1.0, "missing_n": 999}
            _asr_wait = None
            for _ci, _cand in enumerate(_cands):
                _cand_f = _cand.get("file")
                # Guarantee2-C: ASR budget deadline se bandha —
                # per-take 600s x 3 request x 6 take worst-case
                # reserve se kahin zyada tha, step-kill pakka.
                # Photo/render reserve (12 min) bacha kar bacha
                # samay hi ASR ko milega; na samaaye toh infra
                # WAITING (attempt nahi jalega), kill nahi.
                _rem_asr = _deadline_remaining_minutes(env)
                if _rem_asr is not None and _rem_asr < 14:
                    _voc = {
                        "voice": False, "vocal_verified": False,
                        "lyric_alignment_verified": False,
                        "status": "WAITING_FOR_FREE_QUOTA",
                        "reason": (
                            "deadline mein sirf "
                            f"{_rem_asr:.0f} min bache — ASR + "
                            "photo/render nahi samaata, agle run "
                            "mein wahi take jaanchega"),
                        "vocal_report": {}, "alignment": {}}
                else:
                    _env_asr = env
                    if _rem_asr is not None:
                        _env_asr = dict(env) if isinstance(
                            env, dict) else {}
                        _takes_left = max(
                            1, len(_cands) - _ci)
                        _budget_s = max(60.0, min(
                            600.0,
                            (_rem_asr - 12) * 60.0 / _takes_left))
                        try:
                            _cur_b = float(_env_asr.get(
                                "WHISPER_TOTAL_BUDGET_S") or 600)
                        except (TypeError, ValueError):
                            _cur_b = 600.0
                        _env_asr["WHISPER_TOTAL_BUDGET_S"] = str(
                            int(min(_cur_b, _budget_s)))
                    _voc = _verify_song_vocals(
                        _cand_f, lines, _env_asr,
                        audio_report=_cand.get("audio_report"))
                try:
                    _vr = _voc.get("vocal_report") or {}
                    _al = _voc.get("alignment") or {}
                    print("[song-qa] koshish=" + str(_song_try + 1)
                          + ((" take=" + str(_ci + 1))
                             if len(_cands) > 1 else "")
                          + " status=" + str(_voc.get("status"))
                          + " vocal=" + str(_vr.get("status"))
                          + " alignment=" + str(_al.get("status"))
                          + " wajah=" + str(
                              _voc.get("reason") or "-")[:200],
                          flush=True)
                except Exception:
                    pass  # C49:PARSE-GUARD
                _vr_best = _voc.get("vocal_report")
                _lm_best = (_vr_best.get("lyric_match")
                            if isinstance(_vr_best, dict) else None)
                _bs = (_lm_best.get("score")
                       if isinstance(_lm_best, dict) else None)
                _bs = float(_bs) if isinstance(_bs, (int, float)) \
                    and not isinstance(_bs, bool) else -1.0
                _missing_best = (_lm_best.get("missing_lines")
                                 if isinstance(_lm_best, dict)
                                 else None)
                _missing_n = len(_missing_best) \
                    if isinstance(_missing_best, list) else 999
                # Har koshish ka sach log/annotation mein: seed,
                # style-hash, lyrics-hash, whisper route, transcript,
                # duration.
                _vr_log = _vr_best if isinstance(_vr_best, dict) else {}
                _ar_log = _cand.get("audio_report") if isinstance(
                    _cand.get("audio_report"), dict) else {}
                _song_attempt_log.append({
                    "attempt": _song_try + 1,
                    "take": _ci + 1 if len(_cands) > 1 else None,
                    "status": str(_voc.get("status") or "")[:40],
                    "seed": _cand.get("seed"),
                    "style_sha256": _cand.get("style_sha256") or "",
                    "lyrics_sha256": _cand.get("lyrics_sha256")
                                     or _lyr_sha_base,
                    "score": round(_bs, 4) if _bs >= 0 else None,
                    "missing_lines": _missing_n
                                     if _missing_n < 999 else None,
                    "whisper_route": str(
                        _vr_log.get("whisper_route") or "")[:60],
                    "whisper_model": str(
                        _vr_log.get("whisper_model") or "")[:60],
                    "whisper_local_fallback": _vr_log.get(
                        "whisper_local_fallback") is True,
                    "transcript_snippet": str(
                        _vr_log.get("whisper_transcript_snippet")
                        or _vr_log.get("transcript_snippet")
                        or "")[:200],
                    "duration_sec": _ar_log.get("duration_seconds"),
                    # Guarantee2-A log saboot: confidence, extra
                    # shabd, alignment wajah — pehle sirf score/
                    # missing tha, kinare wala fail andhere mein tha.
                    "confidence": _vr_log.get("singing_confidence"),
                    "extra_words": (_lm_best.get("extra_words")
                                    if isinstance(_lm_best, dict)
                                    else None),
                    "alignment_status": str(
                        (_voc.get("alignment") or {}).get("status")
                        or "")[:40]
                    if isinstance(_voc.get("alignment"), dict)
                    else "",
                    "alignment_problems": [
                        str(x)[:160] for x in
                        ((_voc.get("alignment") or {}).get(
                            "problems") or [])[:3]]
                    if isinstance(_voc.get("alignment"), dict)
                    else [],
                    "asr_infra_wait": str(
                        _voc.get("asr_infra_wait") or "")[:80],
                    "reason": str(_voc.get("reason") or "")[:300],
                })
                if _voc.get("status") == "WAITING_FOR_FREE_QUOTA":
                    # ASR quota/route wait infra hai, gaane ki
                    # koshish nahi — attempt nahi jalta. Guarantee2-A:
                    # batch yahi mat todo — agle take ka transcript
                    # cache mein ho sakta hai aur woh bina quota
                    # pass ho sakta hai. Koi pass na ho toh neeche
                    # infra wait hi lautega, attempt phir bhi nahi
                    # jalega.
                    if _asr_wait is None:
                        _asr_wait = (_voc, _cand_f)
                    continue
                _passed_cand = (_voc.get("vocal_verified") is True
                                and _voc.get(
                                    "lyric_alignment_verified") is True)
                _rank = (1 if _passed_cand else 0, -_missing_n, _bs)
                if _round["rank"] is None or _rank > _round["rank"]:
                    _round = {"rank": _rank, "voc": _voc,
                              "file": _cand_f, "song": _cand,
                              "score": _bs, "missing_n": _missing_n}
                if _passed_cand:
                    break
            _round_voc = _round.get("voc") \
                if isinstance(_round.get("voc"), dict) else {}
            _round_passed = (
                _round_voc.get("vocal_verified") is True
                and _round_voc.get("lyric_alignment_verified")
                is True)
            if _asr_wait is not None and not _round_passed:
                _voc, audio_path = _asr_wait
                _waiting_res = _waiting(
                    "WAITING_FOR_FREE_QUOTA",
                    "ASR free quota/route wait — local base "
                    "transcript vocal gate ke liye istemal nahi: "
                    + str(_voc.get("reason") or "")[:500])
                _waiting_res["file"] = audio_path
                _waiting_res["audio_file"] = audio_path
                _waiting_res["artifact"] = os.path.basename(audio_path)
                _waiting_res["vocal_report"] = _voc.get("vocal_report")
                _waiting_res["asr_local_fallback"] = (
                    _voc.get("asr_local_fallback") is True)
                _waiting_res["song_attempt_log"] = _song_attempt_log
                _waiting_res["provider_calls"] = dict(
                    _song_provider_calls)
                if "deadline" in str(_voc.get("reason") or ""):
                    _waiting_res["song_escalation_batch"] = {
                        "tried": False,
                        "wajah": str(_voc.get("reason"))[:300]}
                    job["song_escalation_batch"] = \
                        _waiting_res["song_escalation_batch"]
                _prev = _item_try.get("vocal_attempts")
                _waiting_res["vocal_attempts"] = (
                    _prev if isinstance(_prev, int)
                    and not isinstance(_prev, bool) else 0)
                return _with_snap_plan(_waiting_res, job)
            _voc = _round["voc"]
            audio_path = _round["file"]
            _song_best = _round["song"] if isinstance(
                _round.get("song"), dict) else song
            _bs = _round["score"]
            _missing_n = _round["missing_n"]
            _rank = _round["rank"]
            if _best["rank"] is None or _rank > _best["rank"]:
                _best = {"rank": _rank, "score": _bs, "voc": _voc,
                         "file": audio_path}
            job["voice"] = _voc.get("voice") is True
            job["vocal_verified"] = _voc.get("vocal_verified") is True
            job["lyric_alignment_verified"] = \
                _voc.get("lyric_alignment_verified") is True
            if job["vocal_verified"] and \
                    job["lyric_alignment_verified"]:
                # Jeeta hua seed + style + lyrics hash persist — agli
                # run wahi seed sabse pehle try karegi.
                job["song_winner"] = {
                    "seed": _song_best.get("seed"),
                    "style_sha256": _song_best.get(
                        "style_sha256") or "",
                    # Singing sha hi store ho — _run_song_inner
                    # wahi parkhta hai (display sha store karne
                    # se winner kabhi milta hi nahi tha).
                    "lyrics_sha256": (
                        _song_best.get("lyrics_sha256")
                        or _lyr_sha_base),
                    "attempt": _song_try + 1,
                    "score": round(_bs, 4) if _bs >= 0 else None,
                }
                job["song_attempt_log"] = _song_attempt_log
                break
            # Permanent ilaaj seedhi-2 (29 Dec badlaav): near-miss
            # par kaat-ke-lagana BAND (Rishabh: pata lagega).
            # ACE repaint: wahi turbo model poora asal gaana sun
            # kar gayab line wala hissa andar se dobara gaata hai,
            # transition model khud banata hai. Bounded: ek
            # repaint push/run, best-of-3 seed ek hi push mein,
            # wahi quota/deadline guard jo escalation ka tha.
            if not _repair_done and str(
                    env.get("SONG_LINE_REPAIR") or ""
                    ).strip().lower() != "false":
                # Bounded ek repaint PUSH/run hai: plan na bane
                # (score kam/2 line gayab), guard roke ya src
                # encode fail ho toh push hua hi nahi — mauka
                # yahin kharch mat karo, escalation batch ka
                # near-miss bhi repaint paaye. _repair_done sirf
                # asal repaint call par lagega (neeche).
                try:
                    import song_permanent as _sp
                    _best_dur = None
                    _bar = (_song_best.get("audio_report")
                            if isinstance(_song_best, dict)
                            else None)
                    if isinstance(_bar, dict):
                        _best_dur = _bar.get("duration_seconds")
                    if not isinstance(_best_dur, (int, float)):
                        _best_dur = _sp._probe_duration(audio_path)
                    _plan = _sp.repaint_plan(
                        lines, _voc, _voc.get("alignment"),
                        _best_dur)
                except Exception as _re:
                    _plan = None
                    job["song_repair"] = {
                        "tried": False, "method": "ace-repaint",
                        "wajah": f"repaint plan fail: "
                                 f"{type(_re).__name__}"}
                if _plan is not None:
                    _rep_ok, _rep_wajah = _song_escalation_guard(
                        env, _item_try)
                    if not _rep_ok:
                        job["song_repair"] = {
                            "tried": False, "method": "ace-repaint",
                            "wajah": _rep_wajah, "plan": _plan}
                    else:
                        print("[song-qa] near-miss repaint: line "
                              f"{_plan['target_index']} "
                              f"({_plan['target_line']}) model "
                              "poora gaana sun kar wahi hissa "
                              "dobara gaayega, kaat-jod nahi",
                              flush=True)
                        _src = _sp.encode_src_audio(
                            audio_path, out_dir)
                        if _src.get("error"):
                            job["song_repair"] = {
                                "tried": True, "ok": False,
                                "method": "ace-repaint",
                                "plan": _plan,
                                "wajah": _src["error"]}
                        else:
                            _rep_item = dict(item)
                            _rep_item["id"] = (
                                str(item.get("id") or job_id)
                                + "-repaint")
                            _rep_item["lines"] = list(_base_lines)
                            _rep_item["duration"] = max(
                                10, int(round(float(_best_dur))))
                            _rep_item["repaint"] = {
                                "src_audio_b64": _src["b64"],
                                "src_audio_sha256":
                                    _src["sha256"],
                                "repainting_start":
                                    _plan["repaint_start"],
                                "repainting_end":
                                    _plan["repaint_end"],
                                "instruction":
                                    _plan["instruction"]}
                            for _k in ("song_winner",
                                       "kaggle_kernel_version",
                                       "song_improvement"):
                                _rep_item.pop(_k, None)
                            _env_rep = dict(env) if isinstance(
                                env, dict) else {}
                            _env_rep["ACE_BEST_OF"] = "3"
                            _repair_done = True
                            try:
                                _rep_song = _run_song(
                                    _rep_item, out_dir, _env_rep)
                            except Exception as _se:
                                _rep_song = {
                                    "generation_status": "error",
                                    "generation_error":
                                        str(_se)[:300]}
                            _pc = (_rep_song.get("provider_calls")
                                   if isinstance(_rep_song, dict)
                                   else None)
                            if isinstance(_pc, dict):
                                for _r, _n in _pc.items():
                                    if _r in ("kaggle",
                                              "hf_zerogpu") \
                                            and isinstance(_n, int) \
                                            and not isinstance(
                                                _n, bool) and _n > 0:
                                        _song_provider_calls[_r] = \
                                            _song_provider_calls.get(
                                                _r, 0) + _n
                                job["provider_calls"] = dict(
                                    _song_provider_calls)
                            _rep_cands = []
                            if isinstance(_rep_song, dict) and \
                                    _rep_song.get(
                                        "generation_status") == "done":
                                _st = _rep_song.get("takes")
                                if isinstance(_st, list) and _st:
                                    _rep_cands = [
                                        t for t in _st
                                        if isinstance(t, dict)
                                        and isinstance(
                                            t.get("file"), str)
                                        and os.path.isfile(
                                            t["file"])]
                                elif isinstance(
                                        _rep_song.get("file"), str) \
                                        and os.path.isfile(
                                            _rep_song["file"]):
                                    _rep_cands = [_rep_song]
                            _rep_wajah = ""
                            _rep_passed = False
                            for _rc in _rep_cands:
                                _whole = _verify_song_vocals(
                                    _rc["file"], lines, env,
                                    audio_report=_rc.get(
                                        "audio_report"))
                                if _whole.get(
                                        "vocal_verified") is True \
                                        and _whole.get(
                                            "lyric_alignment_verified"
                                        ) is True:
                                    _voc = _whole
                                    audio_path = _rc["file"]
                                    job["voice"] = True
                                    job["vocal_verified"] = True
                                    job["lyric_alignment_verified"] \
                                        = True
                                    job["song_repair"] = {
                                        "tried": True, "ok": True,
                                        "method": "ace-repaint",
                                        "plan": _plan,
                                        "repaint_seed":
                                            _rc.get("seed"),
                                        "src_audio_sha256":
                                            _src["sha256"]}
                                    job["song_winner"] = {
                                        "seed": _song_best.get(
                                            "seed"),
                                        "style_sha256":
                                            _song_best.get(
                                                "style_sha256")
                                            or "",
                                        "lyrics_sha256":
                                            _song_best.get(
                                                "lyrics_sha256")
                                            or _lyr_sha_base,
                                        "attempt": _song_try + 1,
                                        "repair_line":
                                            _plan["target_index"],
                                        "repair_method":
                                            "ace-repaint",
                                        "repaint_seed":
                                            _rc.get("seed"),
                                    }
                                    job["song_attempt_log"] = \
                                        _song_attempt_log
                                    print("[song-qa] repaint PASS "
                                          "— poora gaana VOCAL_OK "
                                          "+ ALIGNED, kaat-jod "
                                          "nahi", flush=True)
                                    _rep_passed = True
                                    break
                                _rep_wajah = (
                                    "repaint ke baad poora gate "
                                    "fail: " + str(
                                        _whole.get("reason")
                                        or _whole.get("status"))
                                    [:300])
                            if _rep_passed:
                                break
                            if not _rep_cands:
                                _rep_wajah = (
                                    "repaint take nahi aaya: "
                                    + str(_rep_song.get(
                                        "generation_error")
                                        or _rep_song.get(
                                            "generation_status")
                                        or "unknown")[:300])
                            job["song_repair"] = {
                                "tried": True, "ok": False,
                                "method": "ace-repaint",
                                "plan": _plan,
                                "wajah": _rep_wajah}
                            print("[song-qa] repaint nahi chala: "
                                  + _rep_wajah[:240], flush=True)
            # Fail: attempt ginati + escalation, phir usi run
            # mein agli koshish (neeche wala purana wait/block
            # raasta sirf aakhiri koshish par chalega).
            _lyr_sha = _lyr_sha_base
            _prev_att = _item_try.get("vocal_attempts")
            _prev_att = _prev_att if isinstance(_prev_att, int) and \
                not isinstance(_prev_att, bool) and _prev_att >= 0 else 0
            if _item_try.get("vocal_attempts_lyrics_sha") != _lyr_sha:
                _prev_att = 0
            elif _prev_att >= 3:
                # Pichhla cycle 3 fail par ruka tha — naya
                # initiation = naya cycle, warna gaana hamesha
                # ke liye band (run #82 jad). Total cap 9 barkarar.
                _prev_att = 0
            _total = _item_try.get("vocal_attempts_total")
            _total = _total + 1 if isinstance(_total, int) and \
                not isinstance(_total, bool) and _total >= 0 else 1
            _att = _prev_att + 1
            if len(_cands) > 1:
                # Ek batch (best-of-N) hi is run ki koshish hai —
                # 18 takes nahi; sab fail = WAITING_FOR_VOCAL_REVIEW.
                # Total 9 par cap NAHI: cap se (attempt_total,
                # attempt) wahi rehte the aur har raat bilkul wahi
                # 6 seeds dobara aate the — best-of-N hamesha ke liye
                # atak jata. Single path jaisa total badhta hai
                # (<=99 persist), isliye har raat naya batch + naye
                # seeds. _att 3 hi rehta hai (ek batch = ek cycle).
                _total = _total + len(_cands) - 1
                _att = 3
            if _total > 9:
                _att = 3
            job["vocal_attempts"] = _att
            job["vocal_attempts_lyrics_sha"] = _lyr_sha
            job["vocal_attempts_total"] = _total
            # Improvement best koshish se bane, aakhiri se nahi —
            # escalation bigdi koshish ki kamzori par nahi,
            # sabse kareeb wali koshish ki kamzori par lage.
            _win_seed = None
            if isinstance(job.get("song_winner"), dict):
                _win_seed = job["song_winner"].get("seed")
            _imp_attempt = (2 if len(_cands) > 1
                            and not _esc_batch_done else _att)
            _imp = _song_improvement_from_vocal(
                _best["voc"] if isinstance(_best.get("voc"), dict)
                else _voc, attempt=_imp_attempt,
                lyrics_sha256=_lyr_sha, attempt_total=_total,
                winner_seed=_win_seed)
            job["song_improvement"] = _imp
            job["song_attempt_log"] = _song_attempt_log
            if _att < 3:
                # Guarantee2-C: single-take retry dusra/teesra
                # Kaggle push hai — deadline guard bina 3 push
                # 105 min tak ja sakte the (step-kill, saboot
                # gayab). Poora reserve na samaaye toh WAITING
                # (attempt/improvement record ke saath), kill nahi.
                _rem_retry = _deadline_remaining_minutes(env)
                if _rem_retry is not None and _rem_retry < \
                        song_reserve_minutes(env):
                    job["song_escalation_batch"] = {
                        "tried": False,
                        "wajah": (
                            f"deadline mein {_rem_retry:.0f} min "
                            "bache, agli koshish worst-case "
                            f"{song_reserve_minutes(env)} min "
                            "chahiye — agle run mein badli "
                            "recipe se chalegi")}
                    break
                _item_try = dict(_item_try)
                _item_try["vocal_attempts"] = _att
                _item_try["vocal_attempts_lyrics_sha"] = _lyr_sha
                _item_try["vocal_attempts_total"] = _total
                _item_try["song_improvement"] = _imp
                _env_try = env
                continue
            if len(_cands) > 1 and not _esc_batch_done:
                _esc_ok, _esc_wajah = _song_escalation_guard(
                    env, _item_try)
                job["song_escalation_batch"] = {
                    "tried": bool(_esc_ok), "wajah": _esc_wajah,
                    "batch_size": 3 if _esc_ok else 0}
                if _esc_ok:
                    _esc_batch_done = True
                    _item_try = dict(_item_try)
                    _item_try["vocal_attempts"] = 2
                    _item_try["vocal_attempts_lyrics_sha"] = _lyr_sha
                    _item_try["vocal_attempts_total"] = _total
                    _item_try["song_improvement"] = _imp
                    # Purana kernel output nayi recipe ka saboot
                    # nahi — check-existing band, naya push hoga.
                    _item_try.pop("kaggle_kernel_version", None)
                    _env_try = dict(env) if isinstance(
                        env, dict) else {}
                    _env_try["ACE_BEST_OF"] = "3"
                    print("[song-qa] best-of fail — usi run "
                          "escalation batch (3 take, badli recipe) "
                          "chalega", flush=True)
                    continue
                print("[song-qa] escalation batch roka: "
                      + _esc_wajah, flush=True)
            break
        if not (job["vocal_verified"]
                and job["lyric_alignment_verified"]) and str(
                env.get("SONG_DETERMINISTIC_FALLBACK") or ""
                ).strip().lower() != "false":
            # Permanent ilaaj seedhi-3: ACE + repair + escalation
            # sab atke toh deterministic shayari-song — shabd
            # construction se pakke, gaana Approval mein bajega.
            # Label imaandaar (gaya gaana nahi), Final OK owner ka.
            try:
                import song_permanent as _sp_fb
                _fb = _sp_fb.build_deterministic_fallback(
                    lines, out_dir,
                    str(item.get("id") or job_id),
                    seed_text=_lyr_sha_base)
            except Exception as _fbe:
                _fb = {"error": f"{type(_fbe).__name__}: {_fbe}"}
            if isinstance(_fb, dict) and _fb.get("file"):
                audio_path = _fb["file"]
                _voc = {
                    "voice": True, "vocal_verified": True,
                    "lyric_alignment_verified": True,
                    "status": "DETERMINISTIC_FALLBACK",
                    "vocal_report": _fb.get("vocal_report"),
                    "alignment": _fb.get("alignment"),
                    "reason": ""}
                job["voice"] = True
                job["vocal_verified"] = True
                job["lyric_alignment_verified"] = True
                job["song_fallback"] = {
                    "route": _fb.get("route"),
                    "label": "shayari-song (deterministic) — "
                             "ACE gaya gaana nahi",
                    "duration": _fb.get("duration"),
                    "audio_sha256": _fb.get("audio_sha256")}
                job["song_attempt_log"] = _song_attempt_log
                print("[song-qa] deterministic fallback taiyaar "
                      "— gaana Approval mein bajega (label: "
                      "shayari-song deterministic)", flush=True)
            else:
                job["song_fallback"] = {
                    "route": None,
                    "wajah": str((_fb or {}).get("error")
                                 or "fallback fail")[:400]}
                print("[song-qa] deterministic fallback bhi "
                      "fail: " + job["song_fallback"]["wajah"][:240],
                      flush=True)
        if not (job["vocal_verified"]
                and job["lyric_alignment_verified"]):
            # 3 koshish usi run mein ho chuki — ab blocked, sach
            # ke saath (attempt/improvement job par record hai).
            _att = job.get("vocal_attempts") or 3
            if isinstance(_best.get("voc"), dict):
                _voc = _best["voc"]
                if _best.get("file"):
                    audio_path = _best["file"]
            _dl_note = ""
            _esc_b = job.get("song_escalation_batch") or {}
            if _esc_b.get("wajah") and not _esc_b.get("tried"):
                _dl_note = " [" + str(_esc_b["wajah"])[:220] + "]"
            _blk = _blocked(
                f"gaana {_att} baar vocal/lyric jaanch fail "
                "(usi run mein escalation ke saath) — agle "
                "initiation mein badli recipe se retry hoga, "
                "ready package isse nahi rukenge: "
                + str(_voc.get("reason") or "unknown")[:600]
                + _dl_note)
            _blk["generation_status"] = "WAITING_FOR_VOCAL_REVIEW"
            _blk["song_wait_status"] = "WAITING_FOR_VOCAL_REVIEW"
            _blk["vocal_attempts"] = _att
            _blk["vocal_attempts_lyrics_sha"] = job.get(
                "vocal_attempts_lyrics_sha")
            _blk["vocal_attempts_total"] = job.get(
                "vocal_attempts_total")
            _blk["song_improvement"] = job.get("song_improvement")
            _blk["song_winner"] = job.get("song_winner")
            _blk["song_attempt_log"] = _song_attempt_log
            _blk["provider_calls"] = dict(_song_provider_calls)
            _blk["song_escalation_batch"] = job.get(
                "song_escalation_batch")
            _blk["file"] = audio_path
            _blk["audio_file"] = audio_path
            _blk["artifact"] = os.path.basename(audio_path)
            _blk["vocal_report"] = _voc.get("vocal_report")
            _blk["alignment"] = _voc.get("alignment")
            return _with_snap_plan(_blk, job)

        # Chain audit: MP3 audio-ready par hi banao — visual gate
        # roke toh bhi MP3 haath mein rahe (#39/#40 mein MP3 bana hi nahi).
        _mp3_early = _make_mp3_derivative(
            audio_path, out_dir, str(item.get("id") or job_id))
        _song_render_errors = []
        # Guarantee-B item 6: package gate (photo/derivative/
        # acceptance) fail par usi run wajah-sudhaar regen —
        # plan sirf photo-wajah par banta hai, hadd 2 baar,
        # fail photo exclusion ke saath. Baaki wajah par purana
        # QA_FAILED raasta jyon ka tyon hai.
        _pkg_regen_attempt = 0
        _pkg_rerender_attempt = 0
        while True:
            meta = None
            for _attempt in range(1, 3):
                try:
                    meta = song_video.render_song_outputs(
                        job, lines, out_dir, audio_path,
                        vocal_report=_voc.get("vocal_report"),
                        alignment=_voc.get("alignment"))
                except rf.SnapPhotoUnavailable as e:
                    # Guarantee-B: intra-reel dup par gaana seedha band
                    # nahi — dup line usi run naye salt se dobara
                    # (backgrounds ne _regen_line_ids set kar diye
                    # hain), pass line cached rahegi. Quota/missing
                    # mila-jula ho toh purana wait/blocked raasta.
                    _dup_reasons = [str(r) for r in
                                    (getattr(e, "reasons", []) or [])]
                    if _attempt < 2 and _dup_reasons and all(
                            "intra-reel duplicate" in r
                            for r in _dup_reasons):
                        job["_force_regen_photo"] = True
                        job["_photo_seed_salt"] = (
                            str(job.get("_photo_seed_salt") or "")
                            + f"|song-dup-regen-{_attempt}")
                        job["_regen_attempt"] = int(
                            job.get("_regen_attempt") or 0) + 1
                        _song_render_errors.append(
                            f"attempt {_attempt} intra-reel dup — "
                            "usi run naye seed se regen")
                        meta = None
                        continue
                    return _snap_wait_response(e, job)
                except Exception as e:
                    _song_render_errors.append(
                        f"attempt {_attempt} render crash: {_safe_err(e)}")
                    if _attempt == 1:
                        # Doosra attempt pehle se alag: saral concat raasta.
                        job["_render_simple"] = True
                    meta = None
                    continue
                if isinstance(meta, dict) and meta.get("status") == \
                        "preview-ready":
                    break
                _attempt_reasons = []
                if isinstance(meta, dict):
                    _quality = meta.get("quality")
                    if isinstance(_quality, dict) and isinstance(
                            _quality.get("reasons"), list):
                        _attempt_reasons.extend(
                            str(x) for x in _quality["reasons"] if x)
                    _attempt_reasons.append(
                        f"status not preview-ready: {meta.get('status')!r}")
                else:
                    _attempt_reasons.append(
                        f"render returned {type(meta).__name__}")
                _song_render_errors.append(
                    f"attempt {_attempt}: "
                    + _safe_join(_attempt_reasons,
                                 fallback="render result invalid"))
                # 4th trial A6: quality-gate fail par gaane mein
                # regeneration hoti hi nahi thi (break). Bigdi photo
                # wajah-sudhaar ke saath dobara — non-song jaisa.
                if _attempt < 2:
                    job["_force_regen_photo"] = True
                    # Guarantee-B: package-regen ke per-line ids
                    # bache rahein, par visual-review fail line bhi
                    # regen set mein aaye — warna cached bigdi
                    # photo wahi quality fail dohrati rahegi.
                    _vr_fail = {
                        rv["line_id"] for rv in
                        (job.get("visual_reviews") or [])
                        if isinstance(rv, dict)
                        and isinstance(rv.get("line_id"), int)
                        and not isinstance(rv.get("line_id"), bool)
                        and (any(rv.get(f) is not True for f in (
                            "subject_match", "photorealistic",
                            "detail_ok", "natural_appearance",
                            "anatomy_ok", "text_free"))
                             or rv.get("face_status") not in (
                                 "not_present", "uncropped"))}
                    if _vr_fail:
                        job["_regen_line_ids"] = sorted(
                            set(job.get("_regen_line_ids") or [])
                            | _vr_fail)
                    job["_photo_seed_salt"] = (
                        str(job.get("_photo_seed_salt") or "")
                        + f"|song-regen-{_attempt}")
                    meta = None
                    continue
                break

            if not isinstance(meta, dict):
                _out = _blocked(f"song_video render failed after "
                                f"{len(_song_render_errors)} attempts: "
                                + _safe_join(
                                    _song_render_errors,
                                    fallback="render returned non-dict"))
                _out["file"] = audio_path
                _out["audio_file"] = audio_path
                if isinstance(_mp3_early, dict) and not _mp3_early.get("error"):
                    _out["song_outputs"] = {"mp3": _mp3_early}
                _out["song_winner"] = job.get("song_winner")
                _out["song_repair"] = job.get("song_repair")
                _out["song_fallback"] = job.get("song_fallback")
                _out["song_attempt_log"] = _song_attempt_log
                return _with_snap_plan(_out, job)

            outs = meta.get("outputs")
            if not isinstance(outs, dict):
                _output_reasons = [
                    f"song_video outputs missing/malformed after "
                    f"{len(_song_render_errors)} render attempts"]
                _quality = meta.get("quality")
                if isinstance(_quality, dict) and isinstance(
                        _quality.get("reasons"), list):
                    _output_reasons.extend(
                        str(x) for x in _quality["reasons"] if x)
                _output_reasons.extend(_song_render_errors)
                _out = _blocked(_safe_join(
                    _output_reasons,
                    fallback="song_video outputs missing/malformed"))
                _out["file"] = audio_path
                _out["audio_file"] = audio_path
                if isinstance(_mp3_early, dict) and not _mp3_early.get("error"):
                    _out["song_outputs"] = {"mp3": _mp3_early}
                _out["song_winner"] = job.get("song_winner")
                _out["song_repair"] = job.get("song_repair")
                _out["song_fallback"] = job.get("song_fallback")
                _out["song_attempt_log"] = _song_attempt_log
                return _with_snap_plan(_out, job)

            teaser = outs.get("teaser")
            long_ = outs.get("long")
            reasons = []

            # Visual producer wajah SABSE PEHLE (nightly #40): yehi
            # asal jad hai (kis route, HTTP kitna, parse fail) — baaki
            # generic reasons ke peeche dabne se har run andha raha.
            _vr_err_early = job.get("visual_review_error")
            if isinstance(_vr_err_early, str) and _vr_err_early.strip():
                reasons.append("visual review producer fail: "
                               + _vr_err_early.strip()[:rf.VISUAL_REVIEW_ERROR_MAX])
            if meta.get("status") != "preview-ready":
                reasons.append(f"status not preview-ready: {meta.get('status')!r}")
                reasons.extend(_song_render_errors)

            for label, section in (("teaser", teaser), ("long", long_)):
                if not isinstance(section, dict):
                    reasons.append(f"{label} output missing")
                    continue
                path = section.get("file")
                if not isinstance(path, str) or not os.path.isfile(path) or os.path.getsize(path) == 0:
                    reasons.append(f"{label} file absent/empty")
                probe = section.get("probe")
                if not isinstance(probe, dict):
                    reasons.append(f"{label} probe non-dict")
                elif probe.get("ok") is not True:
                    reasons.append(f"{label} probe ok not exactly True")
                sha = section.get("sha256")
                if not isinstance(sha, str) or not sha:
                    reasons.append(f"{label} sha256 missing/empty")

            t_sha = teaser.get("sha256") if isinstance(teaser, dict) else None
            l_sha = long_.get("sha256") if isinstance(long_, dict) else None
            if isinstance(t_sha, str) and isinstance(l_sha, str) and t_sha == l_sha:
                reasons.append("sha256 same")

            # Visual review producer fail ki wajah yahan bhi (song_video
            # gate reasons meta mein hain par pehle generation_error
            # tak aati hi nahi thi — sirf 'status not preview-ready').
            _vr_err = job.get("visual_review_error")
            _mq = meta.get("quality")
            if isinstance(_mq, dict) and isinstance(
                    _mq.get("reasons"), list):
                reasons.extend(
                    str(x) for x in _mq["reasons"] if x and not (
                        _vr_err_early and str(x).startswith(
                            "visual review producer fail:")))
            if reasons:
                reason = _safe_join(reasons, fallback="gaana video gate fail")
                out = _blocked("gaana video gate fail: " + reason)
                out["visual_review_error"] = str(_vr_err or "")[:rf.VISUAL_REVIEW_ERROR_MAX]
                out["visual_reviews"] = job.get("visual_reviews") or []
                # Run #89: saboot attach na ho toh summary photo
                # count 0 dikhata tha, asal pair/distance gum.
                out["photo_manifest"] = (meta.get("photo_manifest")
                                         or job.get("photo_manifest")
                                         or [])
                if isinstance(teaser, dict):
                    tf = teaser.get("file")
                    if isinstance(tf, str) and tf:
                        out["file"] = tf
                        out["artifact"] = os.path.basename(tf)
                if isinstance(_mp3_early, dict) and not _mp3_early.get("error"):
                    outs = dict(outs); outs["mp3"] = _mp3_early
                out["audio_file"] = audio_path
                out["song_outputs"] = outs
                out["song_winner"] = job.get("song_winner")
                out["song_repair"] = job.get("song_repair")
                out["song_fallback"] = job.get("song_fallback")
                out["song_attempt_log"] = _song_attempt_log
                return _with_snap_plan(out, job)

            # Phase5 package gate: photo manifest, derivative verify,
            # independent media acceptance — ek fail toh READY nahi
            _photo_manifest = meta.get("photo_manifest") or \
                job.get("photo_manifest") or []
            _pkg_reasons = []
            _photo_report = None
            _al_in, _vr_in, _verify_probs = _song_verify_inputs(_voc)
            _pkg_reasons.extend(_verify_probs)
            if not _photo_manifest:
                # Run #79: khaali manifest par PASS jhooth tha — per-line
                # photo proof ke bina song package approval-ready nahi.
                _pkg_reasons.append(
                    "photo manifest khaali — per-line photo proof nahi, PASS nahi")
            if _photo_manifest:
                try:
                    from song_photo_gate import validate_song_photos
                    _photo_report = validate_song_photos(
                        _photo_manifest, lines)
                    if not (isinstance(_photo_report, dict)
                            and _photo_report.get("status") == "PASS"):
                        _pkg_reasons.append(
                            "photo gate: " + "; ".join(
                                str(x) for x in
                                (_photo_report or {}).get("problems") or
                                ["fail"])[:300])
                except Exception as e:
                    _pkg_reasons.append(f"photo gate crash: {e}"[:200])
            _deriv = None
            try:
                from song_derivative_verify import verify_song_derivatives
                _deriv = verify_song_derivatives(
                    meta, audio_path=audio_path,
                    song_master_id=str(item.get("id") or job_id),
                    alignment=_al_in,
                    photo_report=_photo_report,
                    vocal_report=_vr_in,
                    mp3=_mp3_early if isinstance(_mp3_early, dict)
                    and not _mp3_early.get("error") else None)
                if not (isinstance(_deriv, dict)
                        and _deriv.get("status") == "READY_FOR_OWNER_REVIEW"):
                    _pkg_reasons.append(
                        "derivative verify: " + "; ".join(
                            str(x) for x in
                            (_deriv or {}).get("problems") or ["fail"])[:300])
            except Exception as e:
                _pkg_reasons.append(f"derivative verify crash: {e}"[:200])
            _accept = {}
            try:
                from song_media_acceptance import (accept_song_long,
                                                   accept_song_master_audio,
                                                   accept_song_teaser)
                _accept = {"master": accept_song_master_audio(audio_path),
                           "long": accept_song_long(long_["file"]),
                           "teaser": accept_song_teaser(teaser["file"])}
                for _k, _r in _accept.items():
                    if not (isinstance(_r, dict) and _r.get("ok") is True):
                        _pkg_reasons.append(
                            f"acceptance {_k}: " + "; ".join(
                                str(x) for x in
                                (_r or {}).get("problems") or ["fail"])[:200])
            except Exception as e:
                _pkg_reasons.append(f"media acceptance crash: {e}"[:200])
            if _pkg_reasons:
                _plan = _song_package_regen_plan(
                    _pkg_reasons, _photo_report, _photo_manifest,
                    _pkg_regen_attempt)
                _replan = None
                if _plan is None:
                    _replan = _song_package_rerender_plan(
                        _pkg_reasons, _pkg_rerender_attempt)
                _rem_regen = _deadline_remaining_minutes(env)
                if (_plan is not None or _replan is not None) \
                        and _rem_regen is not None \
                        and _rem_regen < 6:
                    # Guarantee2-C: photo regen+render deadline
                    # paar step-kill khata tha, jeeta gaana/MP3
                    # saboot gayab. WAITING mein sab preserved —
                    # agla run package wahi se uthayega.
                    # Output-pipe jaanch: re-render par bhi wahi
                    # guard — pehle sirf photo regen par tha,
                    # derivative/acceptance re-render deadline
                    # paar jaakar step-kill kha sakta tha.
                    _out = _waiting(
                        "WAITING_FOR_MEDIA_REVIEW",
                        f"deadline mein {_rem_regen:.0f} min bache "
                        "— photo regen/render agle run mein, "
                        "package wajah: "
                        + _safe_join(_pkg_reasons)[:400])
                    _out["file"] = teaser["file"]
                    _out["artifact"] = os.path.basename(
                        teaser["file"])
                    _out["audio_file"] = audio_path
                    if isinstance(_mp3_early, dict) and \
                            not _mp3_early.get("error"):
                        outs = dict(outs)
                        outs["mp3"] = _mp3_early
                    _out["song_outputs"] = outs
                    _out["visual_reviews"] = \
                        job.get("visual_reviews") or []
                    _out["photo_manifest"] = _photo_manifest
                    _out["photo_report"] = _photo_report
                    _out["derivative_report"] = _deriv
                    _out["song_winner"] = job.get("song_winner")
                    _out["song_repair"] = job.get("song_repair")
                    _out["song_fallback"] = job.get("song_fallback")
                    _out["vocal_verified"] = True
                    _out["lyric_alignment_verified"] = True
                    return _with_snap_plan(_out, job)
                if _plan is not None:
                    _pkg_regen_attempt += 1
                    job["_force_regen_photo"] = True
                    job["_regen_line_ids"] = _plan["regen_line_ids"]
                    job["_regen_line_feedback"] = _plan["feedback"]
                    job["_photo_exclude_sha256"] = sorted(
                        set(job.get("_photo_exclude_sha256") or [])
                        | set(_plan["exclude_sha256"]))
                    job["_photo_exclude_dhash"] = sorted(
                        set(job.get("_photo_exclude_dhash") or [])
                        | set(_plan["exclude_dhash"]))
                    job["_photo_seed_salt"] = (
                        str(job.get("_photo_seed_salt") or "")
                        + f"|pkg-regen-{_pkg_regen_attempt}")
                    job["_regen_attempt"] = int(
                        job.get("_regen_attempt") or 0) + 1
                    _song_render_errors.append(_plan["wajah"])
                    continue
                if _replan is not None:
                    _pkg_rerender_attempt += 1
                    job["_render_simple"] = True
                    _song_render_errors.append(_replan["wajah"])
                    continue
                out = _song_wait("QA_FAILED",
                                 "song package gate fail: "
                                 + _safe_join(_pkg_reasons), env)
                out["file"] = teaser["file"]
                out["artifact"] = os.path.basename(teaser["file"])
                out["audio_file"] = audio_path
                out["song_outputs"] = outs
                out["visual_reviews"] = job.get("visual_reviews") or []
                out["photo_manifest"] = _photo_manifest
                out["photo_report"] = _photo_report
                out["derivative_report"] = _deriv
                out["song_winner"] = job.get("song_winner")
                out["song_repair"] = job.get("song_repair")
                out["song_fallback"] = job.get("song_fallback")
                out["song_attempt_log"] = _song_attempt_log
                return _with_snap_plan(out, job)

            break

        _mp3 = _mp3_early
        if not isinstance(_mp3, dict) or _mp3.get("error"):
            out = _song_wait(
                "QA_FAILED",
                "MP3 derivative fail: "
                + str((_mp3 or {}).get("error") or "unknown"), env)
            out["file"] = teaser["file"]
            out["artifact"] = os.path.basename(teaser["file"])
            out["audio_file"] = audio_path
            out["song_outputs"] = outs
            out["visual_reviews"] = job.get("visual_reviews") or []
            out["photo_manifest"] = _photo_manifest
            out["photo_report"] = _photo_report
            out["derivative_report"] = _deriv
            out["song_winner"] = job.get("song_winner")
            out["song_repair"] = job.get("song_repair")
            out["song_fallback"] = job.get("song_fallback")
            out["song_attempt_log"] = _song_attempt_log
            return _with_snap_plan(out, job)
        outs = dict(outs)
        outs["mp3"] = _mp3
        return _done(teaser["file"], teaser.get("artifact") or os.path.basename(teaser["file"]),
                     {"route": meta.get("background_source") or "",
                      "audio_file": audio_path,
                      "audio_mp3_file": _mp3["file"],
                      # Jeete take ka hi audio_report — song
                      # pehle take ka hai, winner teesra take ho
                      # toh report doosre audio ki jaati thi.
                      "audio_report": (
                          _song_best.get("audio_report")
                          if isinstance(_song_best, dict)
                          and _song_best.get("audio_report")
                          else song.get("audio_report")),
                      "vocal_report": _voc.get("vocal_report"),
                      "alignment": _voc.get("alignment"),
                      "photo_manifest": _photo_manifest,
                      # Injected backgrounds ke visual asset (batch16);
                      # asal snap par khaali, manifest hi raasta hai.
                      "background_assets": meta.get(
                          "background_assets") or [],
                      "photo_report": _photo_report,
                      "derivative_report": _deriv,
                      "acceptance": _accept,
                      "lyrics_record": song.get("lyrics_record"),
                      "song_package": {
                          "song_master_id": str(item.get("id") or job_id),
                          "publishing_permission": False},
                      "duration_sec": meta.get("duration_sec"),
                      "probe": teaser["probe"],
                      "song_outputs": outs,
                      "audio_sha256": meta.get("audio_sha256") or "",
                      "source": "channel-manager-generated",
                      "rights": "own-generated",
                      "vocal_verified": job.get("vocal_verified"),
                      "lyric_alignment_verified":
                          job.get("lyric_alignment_verified"),
                      # Freebuff audit 20 Dec: visual_reviews sirf
                      # job par the, result mein nahi -- summary row
                      # aur gate result se padhte hain, isliye gaana
                      # hamesha "missing verified visual review" par
                      # fail hota tha.
                      "visual_reviews": job.get("visual_reviews") or [],
                      "timing_source": meta.get("timing_source"),
                      "song_winner": job.get("song_winner"),
                      "song_attempt_log": _song_attempt_log,
                      "provider_calls": dict(_song_provider_calls),
                      "snap_plan": job.get("snap_plan")})

    # non-song
    if not lines:
        try:
            res = rf.script_lines(job, history=item.get("_prompt_history"),
                                  hook=hook_text)
        except Exception as e:
            return _with_snap_plan(
                _blocked("script_lines crash: " + _safe_err(e)), job)

        if not isinstance(res, (tuple, list)) or len(res) != 2:
            return _with_snap_plan(
                _blocked("script_lines malformed return"), job)
        lines, _src = res

    if isinstance(lines, list):
        lines = [ln.strip() for ln in lines if isinstance(ln, str) and ln.strip()]
    else:
        lines = []
    if not lines:
        return _with_snap_plan(
            _blocked("script_lines empty/invalid lines"), job)
    job["lines"] = lines

    render_errors = []
    meta = None
    probe = None
    f = None
    preview_file = None
    # Run #50 jad: quality gate fail hote hi loop break ho jata tha --
    # regeneration kabhi hua hi nahi (Rishabh ka aadesh: bigdi photo
    # wajah sudhar kar dobara, 3 koshish), aur bana hua MP4 bhi
    # phenk diya jata tha isliye preview_ready/approval_ready dono 0.
    # Run #60: producer-fail (vision route mare/khaali, verdict hi
    # nahi bana) par photo regen jad nahi sudhaarta — ek retry,
    # phir regen band. Negative verdict (photo bigdi) par 3 regen.
    _producer_fails = 0
    for attempt in range(1, 4):
        try:
            meta = rf.render_with_meta(
                job, lines, out_dir, audio_path=audio_path)
        except rf.SnapPhotoUnavailable as e:
            # B4: intra-reel dup par seedha blocked nahi — dup line
            # usi run naye salt se dobara (hadd attempt 3), pass
            # line cached. Quota/missing mila-jula ho toh purana
            # wait/blocked raasta.
            _reasons = [str(r) for r in (getattr(e, "reasons", [])
                                         or [])]
            if (attempt < 3 and _reasons and all(
                    "intra-reel duplicate" in r for r in _reasons)):
                job["_regen_line_ids"] = sorted(
                    {int(x) - 1 for x in (e.missing or [])
                     if isinstance(x, int) and x > 0})
                job["_force_regen_photo"] = True
                job["_photo_seed_salt"] = f"dup-regen-{attempt}"
                job["_regen_attempt"] = attempt + 1
                render_errors.append(
                    f"attempt {attempt} intra-reel dup line "
                    f"{e.missing} — usi run naye seed se regen")
                meta = None
                continue
            return _snap_wait_response(e, job)
        except Exception as e:
            _fw = _framewala_photo_wait(e, job)
            if _fw is not None:
                return _fw
            render_errors.append(
                f"attempt {attempt} render crash: {_safe_err(e)}")
            if "banned style" in str(e).lower():
                # Run #78: wahi prompt teen baar crash hua. Agla
                # attempt saaf topic + nayi photo seed se alag hoga.
                try:
                    from real_photo_rules import sanitize_banned_style
                    for _k in ("topic", "format_label"):
                        if isinstance(job.get(_k), str):
                            job[_k] = sanitize_banned_style(job[_k])
                except Exception:
                    render_errors.append(
                        "banned style sanitize fail — wahi prompt "
                        "dobara nahi chalega")
                    break
                job["_force_regen_photo"] = True
                job["_photo_seed_salt"] = f"banned-sanitize-{attempt}"
                job["_regen_attempt"] = attempt + 1
                job.pop("editing_photo_proof", None)
            if attempt == 1:
                # Doosra attempt pehle se alag: saral concat raasta.
                job["_render_simple"] = True
            meta = None
            continue

        if not isinstance(meta, dict):
            render_errors.append(
                f"attempt {attempt} render returned non-dict")
            continue
        _any_file = meta.get("file")
        if isinstance(_any_file, str) and _any_file:
            preview_file = _any_file
        if meta.get("status") != "preview-ready":
            reasons = []
            q = meta.get("quality")
            if isinstance(q, dict):
                r = q.get("reasons")
                if isinstance(r, list):
                    reasons.extend(str(x) for x in r if x is not None)
                elif r is not None:
                    reasons.append(str(r))
            if not reasons:
                reasons.append(str(meta.get("status") or "quality gate fail"))
            render_errors.append(
                f"attempt {attempt} quality gate: "
                f"{_safe_join(reasons, fallback='quality gate fail')}")
            _mf = meta.get("file")
            if isinstance(_mf, str) and _mf:
                preview_file = _mf
            _vr_err_now = str(meta.get("visual_review_error")
                              or job.get("visual_review_error") or "")
            if _vr_err_now.strip():
                _producer_fails += 1
                if _producer_fails >= 2:
                    render_errors.append(
                        "visual review producer-fail dusri baar — "
                        "regen band (nayi photo mare vision route "
                        "ko nahi sudhaarti), wajah upar hai")
                    break
            if attempt < 3:
                # Wajah sudhar kar regeneration: nayi photo naye
                # seed se bane, review nayi image par ho. Wahi
                # cached bigdi photo dobara parkhna regeneration
                # nahi hai. _visual_dead_routes jaan-bujh kar nahi
                # phenka: hard-dead route agle attempt mein yaad
                # rahenge.
                # Teen-fix 22 Dec: per-line regen. Fail line
                # visual_reviews se pakki milein aur 1..n-1 hon
                # toh sirf unhi ki photo dobara bane; pass photo
                # cached + pass review exact-sha bandhan se bacha
                # rahega (ensure_visual_reviews). Khaali set
                # (ghair-visual fail), saari line fail, ya
                # editing/ramtech (ek photo saari line ki jad)
                # par purana global regen — wahi fail dohrana
                # band, gate kahin kamzor nahi.
                _fail_ids = set()
                _fail_feedback = {}
                for _rv in (meta.get("visual_reviews")
                            or job.get("visual_reviews") or []):
                    if not isinstance(_rv, dict):
                        continue
                    _lid = _rv.get("line_id")
                    if not isinstance(_lid, int) or \
                            isinstance(_lid, bool):
                        continue
                    _bad_fields = [
                        _f for _f in (
                            "subject_match", "photorealistic",
                            "detail_ok", "natural_appearance",
                            "anatomy_ok", "text_free")
                        if _rv.get(_f) is not True]
                    if _rv.get("face_status") not in (
                            "not_present", "uncropped"):
                        _bad_fields.append("face_status")
                    if _bad_fields:
                        _fail_ids.add(_lid)
                        _fail_feedback[_lid] = (
                            " ".join(_bad_fields) + " "
                            + str(_rv.get("reason") or ""))[:400]
                if _fail_feedback:
                    job["_regen_line_feedback"] = _fail_feedback
                else:
                    job.pop("_regen_line_feedback", None)
                # B25: awaaz/caption/duration fail par photo/vision
                # dobara nahi jalega — visual fail hi na ho toh
                # regen band, wajah upar saaf hai.
                if not _fail_ids and not any(
                        k in " ".join(reasons).lower() for k in (
                            "visual", "photo", "subject",
                            "photorealistic", "face", "detail",
                            "anatomy", "text_free", "natural")):
                    render_errors.append(
                        "ghair-visual gate fail — photo regen band "
                        "(awaaz/caption wajah sudharo, photo wahi)")
                    break
                _n_lines = len(lines)
                if (0 < len(_fail_ids) <= _n_lines
                        and job.get("kind") != "editing"):
                    # B25: saari line fail par bhi per-line regen,
                    # review saaf NAHI — nayi photo par purana
                    # review sha-mel na khaakar khud stale hoga,
                    # oscillation (pass review udna) band.
                    job["_regen_line_ids"] = sorted(_fail_ids)
                else:
                    job.pop("_regen_line_ids", None)
                    job.pop("editing_photo_proof", None)
                job["visual_review_error"] = ""
                job.pop("photo_manifest", None)
                job["_force_regen_photo"] = True
                job["_photo_seed_salt"] = attempt
                job["_regen_attempt"] = attempt + 1
                continue
            break

        f = meta.get("file")
        if not isinstance(f, str) or not f:
            render_errors.append(f"attempt {attempt} render no file")
            continue
        try:
            probe = probe_media(f)
        except Exception as e:
            render_errors.append(
                f"attempt {attempt} ffprobe crash: {_safe_err(e)}")
            continue
        if not isinstance(probe, dict):
            render_errors.append(f"attempt {attempt} ffprobe returned non-dict")
            continue
        if probe.get("ok") is not True:
            ptext = _safe_join(
                probe.get("problems"), fallback="probe ok not True")
            render_errors.append(
                f"attempt {attempt} MP4 ffprobe acceptance fail: {ptext}")
            continue
        break
    if (not isinstance(meta, dict)
            or meta.get("status") != "preview-ready"
            or not isinstance(f, str) or not f
            or not isinstance(probe, dict) or probe.get("ok") is not True):
        reason = _safe_join(render_errors, fallback="unknown render failure")
        out = _blocked(f"render failed after {len(render_errors)} attempts: "
                       + reason)
        if isinstance(meta, dict):
            q = meta.get("quality")
            out["quality"] = q if isinstance(q, dict) else None
            out["visual_review_error"] = str(
                meta.get("visual_review_error")
                or job.get("visual_review_error") or "")[:rf.VISUAL_REVIEW_ERROR_MAX]
            out["visual_reviews"] = meta.get("visual_reviews") or []
            out["photo_manifest"] = meta.get("photo_manifest") or []
            if isinstance(meta.get("audio"), dict):
                out["audio"] = meta["audio"]
        _out_file = f if (isinstance(f, str) and f) else preview_file
        if isinstance(_out_file, str) and _out_file:
            out["file"] = _out_file
            out["artifact"] = os.path.basename(_out_file)
        if isinstance(probe, dict):
            out["probe"] = probe
        return _with_snap_plan(out, job)

    return _done(f, os.path.basename(f),
                 {"route": meta.get("background_source") or "",
                  "duration_sec": meta.get("duration_sec"),
                  "probe": probe, "variety": job.get("variety"),
                  "rendered_effect": meta.get("rendered_effect")
                  or job.get("rendered_effect"),
                  "render_fallback": meta.get("render_fallback") or "",
                  "render_fallback_captions_ok":
                      meta.get("render_fallback_captions_ok"),
                  "quality": meta.get("quality"),
                  "audio": meta.get("audio")
                  if isinstance(meta.get("audio"), dict) else None,
                  "visual_reviews": meta.get("visual_reviews") or [],
                  "photo_manifest": meta.get("photo_manifest")
                  or job.get("photo_manifest") or [],
                  "component_fingerprints":
                      meta.get("component_fingerprints") or [],
                  "snap_plan": job.get("snap_plan")})


def _run_template(item, out_dir, env):
    """kind=template: clip_engine registry (FFmpeg) / Whisper caption /
    Remotion. Item fields: template (naam), image/raw/edited/video/
    audio_path/clips/screenshots/title/words/composition/props —
    runner-local path hone chahiye (state mein file path tabhi kaam
    karega jab file usi runner par ho; na ho toh blocked + wajah)."""
    import clip_engine
    name = str(item.get("template") or item.get("generation_kind")
               or item.get("kind") or "").strip().lower()
    if name in ("caption", "word_caption"):
        name = "word_caption"
    if name not in clip_engine.TEMPLATES:
        return _blocked(
            f"template {name!r} nahi hai — "
            f"{sorted(clip_engine.TEMPLATES)} mein se do")
    kw = {}
    for field in ("image", "raw", "edited", "video", "audio_path",
                  "clips", "screenshots", "title", "subtitle", "words",
                  "composition", "props", "seconds", "demo_name",
                  "channel", "preview"):
        if item.get(field) not in (None, ""):
            kw[field] = item[field]
    # file wale field asal mein hain ya nahi — pehle saaf jaanch
    for field in ("image", "raw", "edited", "video"):
        if field in kw and not os.path.isfile(str(kw[field])):
            return _blocked(
                f"template {name}: {field} file runner par nahi mili "
                f"({kw[field]}) — file pehle generation/artifact se "
                "yahan lao, state mein sirf path likhne se file nahi aati")
    if name == "remotion":
        kw["env"] = env
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, f"{item.get('id') or 'template'}.mp4")
    try:
        r = clip_engine.render_template(name, out, **kw)
    except Exception as e:  # noqa: BLE001
        return _blocked(f"template {name} fail: {e}"[:300])

    # Defensive: render_template must return a dict with "file"
    if not isinstance(r, dict) or not r.get("file"):
        return _blocked(f"template {name} returned invalid result")

    bname = os.path.basename(out)

    def blocked_with(wajah, probe):
        blk = _blocked(wajah)
        blk["file"] = r["file"]
        blk["artifact"] = bname
        blk["probe"] = probe
        return blk

    qa = r.get("qa") if isinstance(r.get("qa"), dict) else {}
    if qa.get("status") == "blocked":
        blk = blocked_with(
            f"template {name} QA blocked (audio_expected="
            f"{qa.get('audio_expected')}, audio_ok={qa.get('audio_ok')})",
            r.get("probe"))
        blk["qa"] = qa
        return blk
    audio_expected = (name == "loudnorm") or bool(kw.get("audio_path"))
    if audio_expected:
        from media_probe import probe_media
        try:
            probe = probe_media(r["file"])
        except Exception as e:  # noqa: BLE001
            return blocked_with(f"template {name} probe fail: {e}"[:300], None)
        if not isinstance(probe, dict):
            return blocked_with(f"template {name} probe invalid result", probe)
        if probe.get("ok") is not True:
            problems = probe.get("problems")
            if not isinstance(problems, list):
                problems_str = ""
            else:
                problems_str = "; ".join(str(item) for item in problems)
            return blocked_with(f"template {name} probe failed: {problems_str}", probe)
    else:
        # Silent-by-design: sanity-check render result only
        rprobe = r.get("probe") if isinstance(r.get("probe"), dict) else None
        if rprobe is None:
            return blocked_with(f"template {name} probe missing", None)
        duration = rprobe.get("duration", 0)
        has_video = rprobe.get("has_video", False)
        duration_valid = (
            isinstance(duration, (int, float)) and
            not isinstance(duration, bool) and
            math.isfinite(duration) and
            duration > 0
        )
        if not duration_valid or has_video is not True:
            return blocked_with(
                f"template {name} silent render invalid: "
                f"duration={duration}, has_video={has_video}", rprobe)
        # WP9: silent/concept final done NAHI — waiting/intermediate
        wait = _waiting(
            "waiting",
            f"template {name} silent/concept intermediate hai — "
            "asal audio/demo ke bina final done band")
        wait["file"] = r["file"]
        wait["artifact"] = bname
        wait["probe"] = rprobe
        wait["qa"] = qa
        return wait

    duration_sec = None
    if isinstance(r.get("probe"), dict):
        duration_sec = r["probe"].get("duration")
    return _done(r["file"], bname,
                 {"route": f"template:{name}",
                  "duration_sec": duration_sec, "qa": qa,
                  "probe": r.get("probe")})


def _run_agnes_video(item, out_dir, env):
    """Direct-video lane: Agnes text-to-video MP4 (9:16).
    Kahin-kahin use -- hero/hook clip; photo reel ki jagah
    har baar nahi. Fail = blocked saaf wajah ke saath."""
    env = env or {}
    # Run #81 P0-2: dead model lane chup-chaap fail na kare aur quota
    # na jale — preflight ne retired agnes video model ko missing bataya hai
    # toh lane saaf 'band' ghoshit karo, backup (photo/song lane)
    # par kaam rukna nahi chahiye.
    try:
        import agnes_video as _av_pre
        import vision_models as _vm_pre
        _vmodel = _av_pre.AGNES_VIDEO_MODEL
        if not _vmodel:
            return _blocked(
                "agnes video lane band: AGNES_VIDEO_MODEL set nahi "
                "(purana dead model hata diya gaya) — photo/song "
                "lane chalao (quota nahi jala)",
                reason_code="MODEL_DEAD")
        if _vm_pre.lane_band("agnes", _vmodel, env=env):
            return _blocked(
                f"agnes video lane band: model {_vmodel} dead "
                "hai, live alive saboot nahi — backup route "
                "chalao (dead model, quota nahi jala)",
                reason_code="MODEL_DEAD")
    except ImportError:
        pass  # C49:OPTIONAL-IMPORT
    if not (env.get("AGNES_API_KEY") or "").strip():
        return _blocked("agnes video: AGNES_API_KEY GitHub "
                        "Secret chahiye (owner step)")
    _scene = (item.get("video_prompt") or item.get("image_prompt")
              or item.get("prompt") or item.get("topic")
              or item.get("title") or "")
    if not str(_scene).strip():
        return _blocked("agnes video prompt khaali hai")
    # 30 Dec jad (quality + pehchan dono): video prompt sirf
    # topic/title tha — na channel pehchan, na motion, na
    # negative. Ab scene sanitize hokar channel ki asal motion
    # (video_prompt) + pehchan/negative suffix dono judte hain;
    # pehchan na mile toh blocked (galat pehchan band, fail-open
    # nahi).
    try:
        from quality_recipes import (video_prompt as _vp,
                                     video_prompt_suffix as _vps)
        prompt = _vp(item.get("channel"),
                     item.get("reel_kind") or item.get("kind"),
                     str(_scene))
        _vsuffix = _vps(channel=item.get("channel"),
                        kind=item.get("reel_kind")
                        or item.get("kind"))
    except Exception as _vp_exc:
        return _blocked(
            f"agnes video channel pehchan fail: {_vp_exc}")
    if _vsuffix not in str(prompt):
        prompt = str(prompt).strip().rstrip(".") + ". " + _vsuffix
    raw_id = re.sub(r'[^A-Za-z0-9_-]', '_',
                    str(item.get('id') or 'agnes-video'))[:80]
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, (raw_id or 'agnes-video') + ".mp4")
    try:
        import agnes_video as _av
        secs = item.get("seconds") or item.get("duration_s") or 5
        mp4, prov = _av.generate_video(
            str(prompt), seconds=int(secs), width=720, height=1280)
    except Exception as e:  # noqa: BLE001
        return _blocked(supabase_sync.redact(
            f"agnes video fail: {e}", env))
    raw_path = path[:-4] + "-raw.mp4"
    with open(raw_path, "wb") as fh:
        fh.write(mp4)
    # 4th trial B1: Agnes MP4 jaisa aata tha waisa likh diya jata
    # tha — silent ho toh common gate (1 video + 1 audio) hamesha
    # block karta tha, dims bhi exact 720x1280 chahiye the. Ab
    # ffmpeg normalize: 1080x1920, audio na ho toh silent AAC.
    import subprocess as _sp
    _has_audio = False
    try:
        _pr = _sp.run(
            ["ffprobe", "-v", "error", "-select_streams", "a",
             "-show_entries", "stream=codec_type", "-of", "csv=p=0",
             raw_path], capture_output=True, text=True, timeout=60)
        _has_audio = "audio" in (_pr.stdout or "")
    except Exception:
        _has_audio = False
    _vf = ("scale=1080:1920:force_original_aspect_ratio=increase,"
           "crop=1080:1920,format=yuv420p")
    if _has_audio:
        _cmd = ["ffmpeg", "-y", "-v", "error", "-i", raw_path,
                "-vf", _vf, "-c:v", "libx264", "-crf", "19",
                "-maxrate", "5M", "-bufsize", "10M",
                "-preset", "superfast", "-c:a", "aac", "-b:a", "128k",
                "-ar", "48000", "-r", "24",
                "-movflags", "+faststart", path]
    else:
        _cmd = ["ffmpeg", "-y", "-v", "error", "-i", raw_path,
                "-f", "lavfi", "-i",
                "anullsrc=channel_layout=stereo:sample_rate=48000",
                "-vf", _vf, "-map", "0:v", "-map", "1:a",
                "-c:v", "libx264", "-crf", "19", "-maxrate", "5M",
                "-bufsize", "10M", "-preset", "superfast",
                "-c:a", "aac", "-b:a", "128k", "-shortest", "-r", "24",
                "-movflags", "+faststart", path]
    try:
        _sp.run(_cmd, check=True, timeout=300)
    except Exception as e:
        return _blocked(supabase_sync.redact(
            f"agnes video normalize fail: {e}", env))
    try:
        os.unlink(raw_path)
    except OSError:
        pass  # C49:CLEANUP
    with open(path, "rb") as fh:
        mp4 = fh.read()
    return _done(path, os.path.basename(path), {
        "route": "agnes-video", "video_route": "agnes-video",
        "video_model": prov.get("model", ""),
        "agnes_video": prov,
        "video_sha256": hashlib.sha256(mp4).hexdigest(),
        "video_bytes": len(mp4)})


_DEFAULT_RUNNERS = {"song": _run_song, "image": _run_image,
                    "agnes_video": _run_agnes_video,
                    "thumbnail": _run_thumbnail,
                    "reel": _run_reel, "template": _run_template,
                    "photo_post": _run_photo_post}


def _package_ready(result, item=None):
    """Song package Approval-ready tabhi jab teaser+long+MP3 teeno
    upload + remote-verified hon. Song na ho toh primary file hi
    package hai (done+media_url par caller bulata hai)."""
    outs = result.get("song_outputs") if isinstance(result, dict) else None
    is_song = False
    for source in (result, item):
        if not isinstance(source, dict):
            continue
        kinds = (source.get("generation_kind"), source.get("kind"),
                 source.get("reel_kind"))
        if any(str(value or "").strip().lower() in
               ("song", "song_reel", "song_master", "song_video",
                "gaana_video")
               for value in kinds):
            is_song = True
            break
    if is_song or (isinstance(outs, dict) and outs):
        if not isinstance(outs, dict):
            return False
        for key in ("teaser", "long", "mp3"):
            o = outs.get(key)
            if not isinstance(o, dict) or not o.get("media_url") \
                    or o.get("upload_status") != "uploaded" \
                    or o.get("remote_verified") is not True:
                return False
        return True
    # Non-song par bina upload/verify ke True jhooth hota — Approval
    # khaali hote hue gate pass na ho.
    return bool(isinstance(result, dict)
                and result.get("media_url")
                and result.get("upload_status") == "uploaded"
                and result.get("remote_verified") is True)


def _upload_with_retry(uploader, fpath, object_path, bucket, env,
                       attempts=3):
    """Transient upload fail par poora gaana/photo dobara generate
    karna quota jalana hai — wahi file 3 baar upload try karo.
    Quota/429 par retry nahi (intezaar, bill nahi)."""
    import inspect as _insp
    import time as _time
    try:
        _params = _insp.signature(uploader).parameters
        _kw = ("bucket" in _params or any(
            v.kind == _insp.Parameter.VAR_KEYWORD
            for v in _params.values()))
    except (TypeError, ValueError):
        _kw = False
    up = {"error": "upload try nahi hua"}
    for _try in range(max(1, attempts)):
        try:
            up = (uploader(fpath, object_path, bucket=bucket)
                  if _kw else uploader(fpath, object_path))
        except Exception as e:  # noqa: BLE001
            up = {"error": supabase_sync.redact(str(e), env)}
        if not isinstance(up, dict):
            up = {"error": "uploader non-dict return"}
        if isinstance(up.get("url"), str) and up["url"].startswith(
                "https://"):
            return up
        _err = str(up.get("error") or "")
        if _quota_error(_err):
            return up
        if _try + 1 < attempts:
            try:
                _delay = float((env or {}).get(
                    "UPLOAD_RETRY_SLEEP_SECONDS", 1.0 * (_try + 1)))
            except (TypeError, ValueError):
                _delay = 1.0
            if _delay > 0:
                _time.sleep(min(_delay, 10.0))
    return up



def _preview_upload(result, item, kind, out_dir, env, uploader):
    """Nightly #41 jad: waiting/blocked gaana media bana (artifact
    82MB) par run_job status!=done par early return karta tha —
    upload hi nahi, Approval/app_state tak media kabhi nahi,
    owner vocal review sun hi nahi sakta tha. Ab preview media
    upload hoga (MP3 derivative samet), preview_only nishan ke
    saath; READY/approval_pending nahi banega — gate kamzor nahi,
    sirf owner review ke liye player zinda hoga."""
    if not isinstance(result, dict):
        return result
    if not callable(uploader):
        result["preview_upload_error"] = "uploader callable nahi hai"
        return result
    fpath = result.get("file")
    if (not isinstance(fpath, str) or not os.path.isfile(fpath)) \
            and isinstance(result.get("audio_file"), str) \
            and os.path.isfile(result["audio_file"]):
        fpath = result["audio_file"]
    if not isinstance(fpath, str) or not os.path.isfile(fpath) \
            or os.path.getsize(fpath) == 0:
        # Run #53: preview media nahi bani aur wajah kahin nahi thi
        # -- chup-chaap return hi jad thi. Ab saaf wajah lagegi.
        result["preview_upload_error"] = (
            "preview file missing/khaali hai: "
            + str(fpath or "-")[:200])
        result["generation_error"] = (
            str(result.get("generation_error") or "")
            + " | preview media nahi bani: "
            + result["preview_upload_error"])[:1600]
        return result
    _raw_id = str(item.get("id") or "job")
    _seg = (_raw_id if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", _raw_id)
            else "job-" + hashlib.sha1(_raw_id.encode()).hexdigest()[:12])
    _prefix = ("test" if (_raw_id.startswith("test-")
                          or item.get("test") is True) else "generation")
    _bucket = "media-test" if _prefix == "test" else None

    def _up(path):
        op = f"{_prefix}/{_seg}/{os.path.basename(path)}"
        up = _upload_with_retry(uploader, path, op, _bucket, env)
        if not isinstance(up, dict):
            up = {"error": "uploader non-dict return"}
        url = up.get("url")
        if up.get("remote_verified") is False or (
                isinstance(up.get("remote_size"), int)
                and up["remote_size"] != os.path.getsize(path)):
            return {"error": "remote read-back size mismatch"}
        if isinstance(url, str) and re.fullmatch(r"https://[^\s]+", url):
            return {"url": url, "bucket": up.get("bucket") or "",
                    "path": up.get("object_path") or op,
                    "remote_verified": up.get("remote_verified") is True
                    or (isinstance(up.get("remote_size"), int)
                        and up["remote_size"] == os.path.getsize(path)),
                    "remote_size": up.get("remote_size")}
        return {"error": str(up.get("error") or "unknown upload error")[:300]}

    up = _up(fpath)
    if up.get("error"):
        result["preview_upload_error"] = supabase_sync.redact(
            up["error"], env)[:300]
        result["generation_error"] = (
            str(result.get("generation_error") or "")
            + f" | preview upload fail: {result['preview_upload_error']}"
        )[:1600]
        # Hole B: primary WAV bucket limit par fail ho toh bhi MP3
        # derivative alag se upload ho — owner gaana sun sake.
        _master = result.get("audio_file") or (
            fpath if fpath.lower().endswith(".wav") else None)
        _mp3o = (result.get("song_outputs") or {}).get("mp3") \
            if isinstance(result.get("song_outputs"), dict) else None
        _mp3 = _mp3o if (isinstance(_mp3o, dict)
                         and isinstance(_mp3o.get("file"), str)
                         and os.path.isfile(_mp3o["file"])) else None
        if _mp3 is None and isinstance(_master, str) \
                and os.path.isfile(_master):
            _cand = _make_mp3_derivative(
                _master, out_dir, str(item.get("id") or _seg))
            if isinstance(_cand, dict) and not _cand.get("error"):
                _mp3 = _cand
        if isinstance(_mp3, dict) and _mp3.get("file"):
            _mup = _up(_mp3["file"])
            if not _mup.get("error"):
                _mp3 = dict(_mp3)
                _mp3["media_url"] = _mup["url"]
                _mp3["media_bucket"] = _mup["bucket"]
                _mp3["media_path"] = _mup["path"]
                _mp3["remote_verified"] = _mup["remote_verified"]
                _mp3["upload_status"] = "uploaded"
                _outs = result.get("song_outputs")
                _outs = dict(_outs) if isinstance(_outs, dict) else {}
                _outs["mp3"] = _mp3
                result["song_outputs"] = _outs
                result["audio_url"] = _mup["url"]
                result["preview_only"] = True
        return result
    result["preview_only"] = True
    result["media_url"] = up["url"]
    result["media_bucket"] = up["bucket"]
    result["media_path"] = up["path"]
    result["media_expires_at"] = (
        datetime.datetime.now(datetime.timezone.utc)
        + datetime.timedelta(days=7)).isoformat()
    result["upload_status"] = "uploaded"
    result["remote_verified"] = up["remote_verified"]
    if isinstance(up.get("remote_size"), int):
        result["remote_size"] = up["remote_size"]
    ext = os.path.splitext(fpath)[1].lower()
    if ext in (".mp4", ".webm", ".mov"):
        result["video_url"] = up["url"]
    elif ext in (".mp3", ".wav", ".m4a", ".ogg"):
        result["audio_url"] = up["url"]
    try:
        _h = hashlib.sha256()
        with open(fpath, "rb") as _fh:
            for _chunk in iter(lambda: _fh.read(1 << 20), b""):
                _h.update(_chunk)
        result["media_sha256"] = "sha256-" + _h.hexdigest()
        result["media_bytes"] = os.path.getsize(fpath)
    except OSError:
        pass  # C49:STAT-GUARD
    # Audio master WAV hai toh MP3 derivative bhi upload — Approval
    # player MP3 bajaye, WAV bada/adhura na atke.
    _audio_master = fpath if ext == ".wav" else result.get("audio_file")
    _mp3_out = (result.get("song_outputs") or {}).get("mp3") \
        if isinstance(result.get("song_outputs"), dict) else None
    if isinstance(_audio_master, str) and os.path.isfile(_audio_master) \
            and not (isinstance(_mp3_out, dict)
                     and _mp3_out.get("media_url")):
        _mp3 = _make_mp3_derivative(
            _audio_master, out_dir, str(item.get("id") or _seg))
        if isinstance(_mp3, dict) and not _mp3.get("error"):
            _mup = _up(_mp3["file"])
            if not _mup.get("error"):
                _mp3 = dict(_mp3)
                _mp3["media_url"] = _mup["url"]
                _mp3["media_bucket"] = _mup["bucket"]
                _mp3["media_path"] = _mup["path"]
                _mp3["remote_verified"] = _mup["remote_verified"]
                _mp3["upload_status"] = "uploaded"
                _outs = result.get("song_outputs")
                _outs = dict(_outs) if isinstance(_outs, dict) else {}
                _outs["mp3"] = _mp3
                result["song_outputs"] = _outs
                result["audio_url"] = _mup["url"]
            else:
                result["preview_upload_error"] = (
                    "MP3 preview upload fail: " + _mup["error"])[:300]
        elif isinstance(_mp3, dict):
            result["preview_upload_error"] = (
                "MP3 derivative fail: "
                + str(_mp3.get("error") or "unknown"))[:300]
    # Blocked visual package: teaser/long bhi preview upload
    _outs = result.get("song_outputs")
    if isinstance(_outs, dict):
        _outs = dict(_outs)
        for _k in ("teaser", "long"):
            _o = _outs.get(_k)
            if isinstance(_o, dict) and isinstance(_o.get("file"), str) \
                    and os.path.isfile(_o["file"]) \
                    and not _o.get("media_url"):
                _oup = _up(_o["file"])
                _o = dict(_o)
                if _oup.get("error"):
                    _o["upload_status"] = "failed"
                else:
                    _o["media_url"] = _oup["url"]
                    _o["media_bucket"] = _oup["bucket"]
                    _o["media_path"] = _oup["path"]
                    _o["remote_verified"] = _oup["remote_verified"]
                    _o["upload_status"] = "uploaded"
                _outs[_k] = _o
        result["song_outputs"] = _outs
    return result



def _preserve_preview_on_block(result):
    """Freebuff F3: late block (registry/novelty fail) par verified
    preview media wipe na ho — preview_only nishan lagao, approval
    hatao, media Approval mein review ke liye bache."""
    if not isinstance(result, dict):
        return result
    _mp3 = ((result.get("song_outputs") or {}).get("mp3")
            if isinstance(result.get("song_outputs"), dict) else None)
    _has = bool(result.get("media_url") or result.get("video_url")
                or result.get("audio_url")
                or (isinstance(_mp3, dict) and _mp3.get("media_url")))
    if _has:
        result["preview_only"] = True
        result.pop("approval_pending", None)
    return result


def _auto_video_thumbnail(result, item, out_dir, env, uploader):
    """Freebuff F7: done reel/song ko asal video frame se thumbnail.
    Fail ho toh job done rahe, thumbnail_error saaf dikhe."""
    import os, shutil, subprocess, hashlib
    try:
        fpath = result.get("file") or ""
        if not (isinstance(fpath, str) and os.path.isfile(fpath)):
            raise ValueError("video file nahi mili")
        ff = shutil.which("ffmpeg")
        if not ff:
            import imageio_ffmpeg
            ff = imageio_ffmpeg.get_ffmpeg_exe()
        os.makedirs(out_dir, exist_ok=True)
        frame = os.path.join(
            out_dir, f"auto-thumb-frame-{item.get('id') or 'job'}.png")
        r = subprocess.run(
            [ff, "-y", "-ss", "1", "-i", fpath, "-frames:v", "1",
             frame], capture_output=True, timeout=60)
        if r.returncode != 0 or not os.path.isfile(frame):
            raise ValueError("frame extraction fail")
        titem = dict(item)
        titem["bg_path"] = frame
        _tt = (item.get("thumbnail_title") or item.get("title")
               or item.get("topic") or "video")
        if str(_tt).strip() == "Test reel — asal MP4 saboot":
            _tt = item.get("topic") or "video"
        titem["thumbnail_title"] = _tt
        tres = _run_thumbnail(titem, out_dir, env)
        if not (isinstance(tres, dict)
                and tres.get("generation_status") == "done"
                and tres.get("file")):
            raise ValueError(str(
                (tres or {}).get("generation_error")
                or "thumbnail render fail")[:300])
        png = tres["file"]
        result["thumbnail_path"] = png
        result["thumbnail_sha256"] = hashlib.sha256(
            open(png, "rb").read()).hexdigest()
        if callable(uploader):
            up = uploader(png, f"thumbnails/{item.get('channel') or 'snap'}"
                               f"/{os.path.basename(png)}")
            url = (up or {}).get("url") if isinstance(up, dict) else ""
            if isinstance(url, str) and url.startswith("https://"):
                result["thumbnail_url"] = url
            else:
                raise ValueError("thumbnail upload URL nahi bana")
        result["thumbnail_error"] = ""
    except Exception as e:  # noqa: BLE001
        result["thumbnail_error"] = f"{type(e).__name__}: {e}"[:300]
    return result


def run_job(item, out_dir, env=None, runners=None, uploader=None):
    kind = None
    if not isinstance(item, dict):
        r = _blocked("item dict nahi hai")
        r["kind"] = kind
        return r
    if env is not None and not isinstance(env, dict):
        if hasattr(env, "keys"):
            env = dict(env)
        else:
            r = _blocked("env dict/None hona chahiye")
            r["kind"] = kind
            return r
    if runners is not None and not isinstance(runners, dict):
        r = _blocked("runners dict/None hona chahiye")
        r["kind"] = kind
        return r
    if not isinstance(out_dir, str) or not out_dir.strip():
        r = _blocked("out_dir empty/non-string hai")
        r["kind"] = kind
        return r

    env = env if env is not None else os.environ
    runners = {**_DEFAULT_RUNNERS, **(runners or {})}
    kind = job_kind(item)

    if kind is None:
        wajah = (f"generation kind samajh nahi aaya: "
                 f"{item.get('generation_kind') or item.get('kind')!r}"
                 " — song/image/thumbnail/reel mein se do")
        r = _blocked(wajah)
        r["kind"] = kind
        return r

    runner = runners.get(kind)
    if not callable(runner):
        r = _blocked(f"runner for kind {kind!r} callable nahi hai")
        r["kind"] = kind
        return r

    try:
        os.makedirs(out_dir, exist_ok=True)
    except Exception as e:
        r = _blocked(supabase_sync.redact(f"out_dir bana nahi: {e}", env))
        r["kind"] = kind
        return r

    try:
        result = runner(item, out_dir, env)
    except Exception as e:
        result = _blocked(supabase_sync.redact(
            f"{kind} generation fail: {type(e).__name__}: {e}", env))

    if not isinstance(result, dict):
        result = _blocked(f"runner ne dict return nahi kiya: {type(result).__name__}")
    result.setdefault("kind", kind)
    result.setdefault("generation_error", "")
    result.setdefault("media_url", "")

    status = result.get("generation_status")
    allowed = {"done", "blocked", "rendered", "waiting",
               "WAITING_FOR_FREE_GPU", "WAITING_FOR_FREE_QUOTA",
               "waiting_for_free_gpu", "waiting_for_free_quota",
               "WAITING_FOR_LYRICS", "WAITING_FOR_VOCAL_REVIEW",
               "WAITING_FOR_LYRIC_ALIGNMENT", "QA_FAILED",
               "WAITING_FOR_MEDIA_REVIEW"}  # A46 _waiting wala status
    if status not in allowed:
        r = _blocked(f"invalid generation_status: {status!r}")
        r["kind"] = kind
        return r

    if status != "done":
        # #41: waiting/blocked media preview upload — Approval
        # review player ke liye, READY nahi banega.
        return _preview_upload(result, item, kind, out_dir, env, uploader)

    # Verify the file is really there and non-empty.
    fpath = result.get("file")
    if not isinstance(fpath, str) or not fpath:
        r = _blocked("done par file missing/non-string")
        r["kind"] = kind
        return r
    try:
        file_ok = os.path.isfile(fpath) and os.path.getsize(fpath) > 0
    except OSError:
        file_ok = False
    if not file_ok:
        r = _blocked(f"file bani hi nahi / khaali hai: {fpath}")
        r["kind"] = kind
        return r

    # WP10 common gate: done se pehle asal media jaanch.
    # Fail = blocked, file/artifact/probe barkarar (saboot na khoye)
    _gate_problems = []
    try:
        if kind in ("reel", "template", "agnes_video"):
            from media_probe import probe_media as _pm
            _qa = result.get("qa") if isinstance(
                result.get("qa"), dict) else {}
            # Final jaanch: agnes normalize 1080x1920 karta hai,
            # gate 720x1280 maangta tha -- lane kabhi pass nahi.
            _w = _qa.get("width") if isinstance(
                _qa.get("width"), int) and _qa["width"] > 0 else 1080
            _h = _qa.get("height") if isinstance(
                _qa.get("height"), int) and _qa["height"] > 0 else 1920
            _probe = _pm(fpath, width=_w, height=_h,
                         min_duration=3 if kind == "reel" else 1,
                         allow_silent=(kind == "agnes_video"))
            result["probe"] = _probe
            if not isinstance(_probe, dict) or _probe.get("ok") is not True:
                _gate_problems = list(
                    (_probe or {}).get("problems") or ["probe fail"])
        elif kind == "song":
            from media_probe import probe_audio as _pa
            _probe = _pa(fpath)
            result["probe"] = _probe
            if not isinstance(_probe, dict) or _probe.get("ok") is not True:
                _gate_problems = list(
                    (_probe or {}).get("problems") or ["audio probe fail"])
        elif kind in ("thumbnail", "image", "photo_post"):
            with open(fpath, "rb") as _fh:
                _head = _fh.read(16)
            if not (_head.startswith(b"\x89PNG\r\n\x1a\n")
                    or _head.startswith(b"\xff\xd8\xff")):
                _gate_problems = ["image magic PNG/JPG nahi hai"]
            else:
                # Approval record mein probe_ok jhootha False na
                # jaye — image gate asal mein pass hua hai.
                result["probe"] = {"ok": True, "kind": "image-magic"}
    except Exception as _ge:
        _gate_problems = [f"common gate crash: {_ge}"]
    if _gate_problems:
        result["generation_status"] = "blocked"
        result["generation_error"] = (
            "common media gate fail: "
            + "; ".join(str(x) for x in _gate_problems)[:300])
        result["kind"] = kind
        return result

    # Telegram archive (backend e): only if enabled.
    try:
        from storage_archive import archive_file
        arch = archive_file(
            fpath,
            caption=f"{item.get('channel') or ''} "
                    f"{item.get('title') or item.get('id') or ''}".strip(),
            manifest_path=os.path.join(out_dir, "archive-manifest.json"),
            env=env, channel=item.get("channel"),
            job_id=item.get("id"))
        if not isinstance(arch, dict):
            arch = {"status": "archive file non-dict"}
        result["archive"] = arch
    except Exception as e:
        result["archive"] = {
            "status": supabase_sync.redact(f"archive jaanch fail: {e}", env)[:200]
        }

    # Primary upload.
    if uploader is not None:
        if not callable(uploader):
            result["generation_status"] = "rendered"
            result["upload_status"] = "failed"
            result["generation_error"] = "uploader callable nahi hai"
            result["media_note"] = "uploader galat hai"
        else:
            _raw_id = str(item.get('id') or 'job')
            _seg = (_raw_id if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", _raw_id)
                    else "job-" + hashlib.sha1(_raw_id.encode()).hexdigest()[:12])
            _prefix = ("test" if (_raw_id.startswith("test-")
                                  or item.get("test") is True)
                       else "generation")
            object_path = f"{_prefix}/{_seg}/{os.path.basename(fpath)}"
            # ChatGPT Generation Fix: test media alag bucket
            # media-test, asal media-temp — mili hui jagah band.
            _bucket = "media-test" if _prefix == "test" else None
            result["media_bucket"] = _bucket or ""
            result["media_path"] = object_path
            up = _upload_with_retry(uploader, fpath, object_path,
                                    _bucket, env)
            if not isinstance(up, dict):
                up = {"error": "uploader non-dict return"}

            url = up.get("url")
            # Remote read-back jhooth/mismatch = uploaded nahi (15 Dec)
            if up.get("remote_verified") is False or (
                    isinstance(up.get("remote_size"), int)
                    and up["remote_size"] != os.path.getsize(fpath)):
                up = {"error": "remote read-back size mismatch — "
                               "bucket file local file se nahi mili"}
                url = None
            if isinstance(url, str) and re.fullmatch(r'https://[^\s]+', url):
                result["media_url"] = url
                result["media_bucket"] = up.get("bucket") or ""
                result["media_path"] = up.get("object_path") or object_path
                result["media_expires_at"] = (
                    datetime.datetime.now(datetime.timezone.utc)
                    + datetime.timedelta(days=7)).isoformat()
                result["upload_status"] = "uploaded"
                field = {"thumbnail": "thumbnail_url", "song": "audio_url",
                         "reel": "video_url", "template": "video_url",
                         "agnes_video": "video_url"}.get(kind)
                if field:
                    result[field] = url
                result["media_note"] = up.get("note") or ""
                result["remote_verified"] = (
                    up.get("remote_verified") is True
                    or (isinstance(up.get("remote_size"), int)
                        and up["remote_size"] == os.path.getsize(fpath)))
                if isinstance(up.get("remote_size"), int):
                    result["remote_size"] = up["remote_size"]
            else:
                err = up.get("error") or "unknown upload error"
                if not isinstance(err, str):
                    err = str(err)
                safe_err = supabase_sync.redact(err, env)[:300]
                # Quota khatm = WAITING (bill nahi, retry quota
                # reset par); baaki upload fail = rendered retry.
                if _quota_error(safe_err):
                    result["generation_status"] = \
                        "WAITING_FOR_FREE_QUOTA"
                else:
                    result["generation_status"] = "rendered"
                result["upload_status"] = "failed"
                result["generation_error"] = (
                    "file bani (rendered) par upload fail: "
                    f"{safe_err} — agla nightly retry karega")
                result["media_note"] = (
                    f"public URL nahi bana ({safe_err}) — file "
                    "nightly artifact mein hai")

    # Song upload: teaser + long MP4 + MP3 derivative.
    if (result.get("generation_status") == "done" and uploader is not None
            and callable(uploader)):
        _outs = result.get("song_outputs")
        _mp3_missing = isinstance(_outs, dict) and bool(
            _outs.get("long")) and not _outs.get("mp3")
        if _mp3_missing:
            result["generation_status"] = "rendered"
            result["upload_status"] = "failed"
            result["generation_error"] = (
                "gaana MP3 derivative gayab hai — package adhoora, "
                "retry hoga")
        if isinstance(_outs, dict) and _outs.get("long") \
                and not _mp3_missing:
            for _key in ("teaser", "long", "mp3"):
                _orig = _outs.get(_key)
                if isinstance(_orig, dict):
                    _o = dict(_orig)
                else:
                    _o = {}
                    if _key == "long":
                        result["generation_status"] = "rendered"
                        result["upload_status"] = "failed"
                        result["generation_error"] = "gaana long MP4 me file nahi hai"
                        _outs[_key] = _o
                        continue
                if _key == "teaser" and result.get("media_url"):
                    _o["media_url"] = result["media_url"]
                    _o["media_path"] = result.get("media_path") or ""
                    _o["media_bucket"] = result.get("media_bucket") or ""
                    _o["remote_verified"] = \
                        result.get("remote_verified") is True
                    if isinstance(result.get("remote_size"), int):
                        _o["remote_size"] = result["remote_size"]
                    _o["upload_status"] = "uploaded"
                else:
                    _f = _o.get("file")
                    if not isinstance(_f, str) or not _f:
                        # MP3/long/teaser teeno lazmi — pehle mp3
                        # gayab ho toh bhi done/READY ho jata tha aur
                        # Approval mein MP3 bajta hi nahi tha.
                        result["generation_status"] = "rendered"
                        result["upload_status"] = "failed"
                        result["generation_error"] = (
                            f"gaana {_key} me file nahi hai — "
                            "package adhoora, retry hoga")
                        _o["upload_status"] = "failed"
                    else:
                        _path = f"{_prefix}/{_seg}/{os.path.basename(_f)}"
                        _up = _upload_with_retry(
                            uploader, _f, _path,
                            "media-test" if _prefix == "test" else None,
                            env)
                        if not isinstance(_up, dict):
                            _up = {"error": "uploader non-dict return"}
                        _url = _up.get("url")
                        # Remote read-back mismatch par URL sach nahi
                        # (primary wala niyam song_outputs par bhi).
                        if _up.get("remote_verified") is False or (
                                isinstance(_up.get("remote_size"), int)
                                and _up["remote_size"] != os.path.getsize(_f)):
                            _up = {"error": "remote read-back size "
                                            "mismatch — bucket file "
                                            "local se nahi mili"}
                            _url = None
                        if isinstance(_url, str) and re.fullmatch(r'https://[^\s]+', _url):
                            _o["media_url"] = _url
                            _o["media_bucket"] = _up.get("bucket") or ""
                            _o["media_path"] = _up.get("object_path") or _path
                            _o["remote_verified"] = (
                                _up.get("remote_verified") is True
                                or (isinstance(_up.get("remote_size"), int)
                                    and _up["remote_size"]
                                    == os.path.getsize(_f)))
                            if isinstance(_up.get("remote_size"), int):
                                _o["remote_size"] = _up["remote_size"]
                            _o["upload_status"] = "uploaded"
                        else:
                            _o["upload_status"] = "failed"
                            result["generation_status"] = "rendered"
                            result["upload_status"] = "failed"
                            _err = _up.get("error") or "unknown"
                            if not isinstance(_err, str):
                                _err = str(_err)
                            safe_err = supabase_sync.redact(_err, env)[:300]
                            result["generation_error"] = (
                                f"gaana {_key} bana par upload fail: "
                                f"{safe_err} — agla nightly retry karega")
                _outs[_key] = _o
                if _key == "mp3" and _o.get("media_url"):
                    # Hole A: done package mein audio_url naya MP3 hi
                    # ho, purana audio_url player mein na baje.
                    result["audio_url"] = _o["media_url"]

    if (result.get("generation_status") == "rendered"
            and callable(uploader)):
        # Run #53: MP4 bana, upload atka, Approval card bina preview
        # media ke reh gaya. Preview upload doosra mauka hai --
        # transient fail par media card tak pahunchega, package
        # pura sabit ho tabhi done hoga, gate kamzor nahi.
        result = _preview_upload(result, item, kind, out_dir, env,
                                 uploader)
        if result.get("media_url") and _package_ready(result, item):
            result["generation_status"] = "done"
            result["upload_status"] = "uploaded"
            result.pop("preview_only", None)
            result["generation_error"] = ""
    # Exact SHA/bytes + durable Approval-pending record (15 Dec):
    # READY/Approval ka saboot yahi hai — file badli toh SHA badlega,
    # purana approval apne aap bekaar. Rights asal source se, andaza nahi.
    try:
        import hashlib as _hl2
        _h = _hl2.sha256()
        with open(fpath, "rb") as _fh:
            for _chunk in iter(lambda: _fh.read(1 << 20), b""):
                _h.update(_chunk)
        result["media_sha256"] = "sha256-" + _h.hexdigest()
        result["media_bytes"] = os.path.getsize(fpath)
    except OSError:
        result["media_sha256"] = ""
        result["media_bytes"] = 0
    if (result.get("generation_status") == "done"
            and kind in ("reel", "song", "song_reel", "template")
            and not result.get("thumbnail_url")):
        result = _auto_video_thumbnail(result, item, out_dir, env,
                                       uploader)
    if result.get("generation_status") == "done" and result.get("media_url"):
        result["approval_pending"] = {
            "job_id": str(item.get("id") or ""),
            "channel": str(item.get("channel") or ""),
            "kind": kind,
            "sha256": result["media_sha256"],
            "bytes": result["media_bytes"],
            "bucket": result.get("media_bucket") or "",
            "path": result.get("media_path") or "",
            "rights": str(result.get("rights")
                          or item.get("rights") or "yellow"),
            "probe_ok": (result.get("probe") or {}).get("ok") is True
            if isinstance(result.get("probe"), dict) else False,
            "remote_verified": result.get("remote_verified") is True,
            "package_ready": _package_ready(result, item),
            "status": "pending",
            "created_at": datetime.datetime.now(
                datetime.timezone.utc).isoformat()}
    result.setdefault("kind", kind)
    result.setdefault("generation_status", result.get("generation_status", "blocked"))
    result.setdefault("generation_error", "")
    result.setdefault("media_url", "")
    return result


def _media_audio_novelty_gate(state, result, channel, job_id, kind, env=None):
    """batch15: final/long/teaser/per-line photo/thumbnail + master audio
    perceptual repeat gate, asset_registry se PEHLE. Blocked par registry
    snapshot wapas (novelty commit nahi); waiting (solid/borderline) par
    module ka register barkarar taaki wahi dobara na aaye. Fail-closed."""
    import copy as _copy
    if not isinstance(state, dict) or not isinstance(result, dict):
        return {"ok": False, "status": "blocked",
                "wajah": "media novelty: state/result malformed"}
    reg = state.get("mediaFingerprints")
    if reg is None:
        reg = state["mediaFingerprints"] = []
    if not isinstance(reg, list):
        return {"ok": False, "status": "blocked",
                "wajah": "media novelty: registry malformed"}
    snapshot = _copy.deepcopy(reg)
    try:
        import media_novelty as _mn
        import audio_novelty as _an
    except Exception as e:
        return {"ok": False, "status": "blocked",
                "wajah": f"media novelty module fail: {type(e).__name__}"}
    outs = result.get("song_outputs") or {}
    if not isinstance(outs, dict):
        outs = {}
    targets = []  # (path, role, media|audio)
    final = result.get("file")
    if isinstance(final, str) and final:
        ext = os.path.splitext(final)[1].lower()
        if ext in (".mp4", ".mov", ".webm", ".mkv"):
            targets.append((final, "song_teaser" if (outs.get("long") or {})
                            .get("file") else "final", "video"))
        elif ext in (".jpg", ".jpeg", ".png", ".webp"):
            targets.append((final, "thumbnail" if kind == "thumbnail"
                            else "final", "image"))
        elif ext in (".mp3", ".wav", ".m4a", ".aac", ".ogg"):
            targets.append((final, "song_master", "audio"))
    long_file = (outs.get("long") or {}).get("file") \
        if isinstance(outs.get("long"), dict) else None
    if isinstance(long_file, str) and long_file and long_file != final:
        targets.append((long_file, "song_long", "video"))
    for m in result.get("photo_manifest") or []:
        if isinstance(m, dict) and isinstance(m.get("path"), str) \
                and m["path"]:
            targets.append((m["path"], "per_line", "image"))
    audio_file = result.get("audio_file")
    if isinstance(audio_file, str) and audio_file and audio_file != final:
        targets.append((audio_file, "song_master", "audio"))
    # batch28 (thumbnail-variant novelty): thumbnail job ke SAARE
    # A/B/C variant check+register honge, sirf main nahi. Variant
    # list maujood par khaali/malformed = fail-closed. List hi na ho
    # toh single-file thumbnail hai — unselected variant hai hi
    # nahi, main ka check+register barkarar (runner contract).
    _variant_sha = {}
    if kind == "thumbnail" and "thumbnail_variants" in result:
        _vars = result.get("thumbnail_variants")
        if not isinstance(_vars, list) or not _vars:
            return {"ok": False, "status": "blocked",
                    "wajah": "thumbnail variants list nahi mili — "
                             "variant novelty jaanch band"}
        _seen_var = set()
        for _v in _vars:
            if not isinstance(_v, dict) \
                    or _v.get("variant") not in ("A", "B", "C") \
                    or _v.get("variant") in _seen_var \
                    or not isinstance(_v.get("path"), str) \
                    or not _v["path"] \
                    or not isinstance(_v.get("sha256"), str) \
                    or len(_v["sha256"]) != 64 \
                    or any(ch not in "0123456789abcdef"
                           for ch in _v["sha256"]):
                return {"ok": False, "status": "blocked",
                        "wajah": "thumbnail variant entry malformed hai"}
            _seen_var.add(_v["variant"])
            _variant_sha[_v["path"]] = _v["sha256"]
            if _v["path"] != final:
                targets.append((_v["path"], "thumbnail", "image"))
        if isinstance(final, str) and final not in _variant_sha:
            return {"ok": False, "status": "blocked",
                    "wajah": "main thumbnail variants list mein nahi hai"}
    if not targets:
        return {"ok": False, "status": "blocked",
                "wajah": "media novelty: jaanchne layak media file nahi mili"}
    for path, role, media_kind in targets:
        if media_kind == "audio":
            fp = _an.fingerprint_audio_path(path)
            if not (isinstance(fp, dict) and fp.get("kind") == "audio"):
                res = fp if isinstance(fp, dict) else {}
                state["mediaFingerprints"] = snapshot
                return {"ok": False,
                        "status": res.get("status") or "blocked",
                        "wajah": "audio novelty: " + str(
                            res.get("wajah") or "fingerprint fail")}
            res = _an.check_and_register(state, fp, str(job_id), channel,
                                         role, env=env)
        else:
            fp = (_mn.fingerprint_video_path(path) if media_kind == "video"
                  else _mn.fingerprint_image_path(path))
            if not (isinstance(fp, dict) and fp.get("ok") is True):
                state["mediaFingerprints"] = snapshot
                return {"ok": False, "status": "blocked",
                        "wajah": "media novelty: " + str(
                            (fp or {}).get("wajah") or "fingerprint fail")}
            if path in _variant_sha \
                    and fp.get("sha256") != _variant_sha[path]:
                state["mediaFingerprints"] = snapshot
                return {"ok": False, "status": "blocked",
                        "wajah": "thumbnail variant sha256 file se "
                                 "nahi milta"}
            res = _mn.check_and_register(state, fp, str(job_id), channel,
                                         role, env=env)
        if not (isinstance(res, dict) and res.get("ok") is True):
            status = (res or {}).get("status") or "blocked"
            if status == "blocked":
                state["mediaFingerprints"] = snapshot
            return {"ok": False, "status": status,
                    "wajah": str((res or {}).get("wajah")
                                 or "media/audio repeat gate fail")}
    # component loop (15 Dec component-novelty draft): reel ke andar
    # ki photo/screenshot/composite + voiceover + BGM fingerprint.
    # Malformed component fail-closed; blocked par snapshot rollback,
    # waiting par reservation barkarar (upar wale niyam hi).
    components = result.get("component_fingerprints")
    checked = len(targets)
    if components is not None:
        if not isinstance(components, list):
            state["mediaFingerprints"] = snapshot
            return {"ok": False, "status": "blocked",
                    "wajah": "component_fingerprints list nahi hai"}
        import json as _json
        seen_comp = set()
        for comp in components:
            if not isinstance(comp, dict) \
                    or not isinstance(comp.get("fp"), dict) \
                    or not isinstance(comp.get("role"), str):
                state["mediaFingerprints"] = snapshot
                return {"ok": False, "status": "blocked",
                        "wajah": "component fingerprint malformed hai"}
            role = comp["role"]
            try:
                key = (role, _json.dumps(comp["fp"], sort_keys=True))
            except (TypeError, ValueError):
                state["mediaFingerprints"] = snapshot
                return {"ok": False, "status": "blocked",
                        "wajah": "component fingerprint malformed hai"}
            if key in seen_comp:
                continue        # same-job cyclic dedupe
            seen_comp.add(key)
            if role in _an.ROLES:
                res = _an.check_and_register(
                    state, comp["fp"], str(job_id), channel, role,
                    env=env)
            elif role in _mn.ROLES:
                res = _mn.check_and_register(
                    state, comp["fp"], str(job_id), channel, role,
                    env=env)
            else:
                state["mediaFingerprints"] = snapshot
                return {"ok": False, "status": "blocked",
                        "wajah": f"component role galat hai: {role!r}"}
            checked += 1
            if not (isinstance(res, dict) and res.get("ok") is True):
                status = (res or {}).get("status") or "blocked"
                if status == "blocked":
                    state["mediaFingerprints"] = snapshot
                return {"ok": False, "status": status,
                        "wajah": f"component {role}: " + str(
                            (res or {}).get("wajah")
                            or "component repeat gate fail")}
    return {"ok": True, "status": "ok", "checked": checked}


def _nov_item_week(item):
    """Valid week/date for fresh seed variation (never invents a week)."""
    import datetime as _dt
    _now = _dt.datetime.now(_dt.timezone(_dt.timedelta(
        hours=5, minutes=30)))
    _wk = str(item.get("week_key") or "").strip()
    if not re.fullmatch(r"\d{4}-W\d{2}", _wk):
        _iso = _now.isocalendar()
        _wk = f"{_iso[0]}-W{_iso[1]:02d}"
    _day = str(item.get("requested_at") or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", _day):
        _day = _now.date().isoformat()
    return _wk, _day


def _fresh_regen_item(item, channel, kind, attempt, state=None):
    """Fresh content for a novelty retry. Mutates item, keeps same id.

    Auto/seed jobs get a new unseen topic + format/rotation. Owner-fixed
    jobs keep their text and only get a new visual angle. Seeds always
    change so BGM/photo variation is real, not only a counter in state.
    """
    if not isinstance(item, dict):
        return False
    import hashlib as _hl
    _rc = item.get("retry_count")
    _rc = _rc if isinstance(_rc, int) and not isinstance(_rc, bool) \
        and _rc >= 0 else 0
    _nv = item.get("novelty_variation")
    _nv = _nv if isinstance(_nv, int) and not isinstance(_nv, bool) \
        and _nv >= 0 else 0
    _nxt = max(_rc, _nv) + 1
    item["retry_count"] = _nxt
    item["novelty_variation"] = _nxt
    item["_regen_attempt"] = attempt
    item["_force_regen_photo"] = True
    item["_photo_seed_salt"] = f"regen-{attempt}-{_nxt}"
    item["bgm_nonce"] = f"{item.get('id') or ''}|{attempt}|{_nxt}"
    _id = str(item.get("id") or "")
    _src = str(item.get("source") or "").lower()
    _auto = bool(
        item.get("seed_placeholder") is True
        or _id.startswith("test-reel-")
        or not (item.get("script") or item.get("lines")
                or item.get("lyrics") or item.get("lyrics_record")))
    _kind_l = str(kind or "").lower()
    # Run #58: weekly gaana generation_kind=song_reel hota hai aur
    # job_kind use "reel" bana deta hai — sirf kind dekhne se
    # gaana song-branch mein gaya hi nahi; seed_placeholder wala
    # gaana auto-seed raaste par shayari topic/kind mein badal
    # sakta tha. Gaane ki pehchan item ke apne field se bhi.
    # Lyrics owner ke hain: script/lines/lyrics kabhi nahi
    # badlenge — purani kabhi-na-bani entry ka takraav novelty
    # gate ke stale-skip se hatega, lyrics ghuma kar nahi.
    _is_song_item = bool(
        _kind_l in ("song", "song_reel", "song_master",
                    "song_video", "gaana", "gaana_video")
        or str(item.get("reel_kind") or "").strip().lower() == "song"
        or str(item.get("generation_kind") or "").strip().lower()
        in ("song", "song_reel", "song_master", "song_video",
            "gaana", "gaana_video")
        or str(item.get("kind") or "").strip().lower()
        in ("song", "song_master")
        or _id.startswith("snap-song-"))
    if _is_song_item:
        for _k in ("snap_plan", "variety", "hook_line"):
            item.pop(_k, None)
        return True
    if _auto:
        try:
            import weekly_queue as _wq
            if channel == "snap":
                _rk = str(item.get("reel_kind") or item.get("kind")
                          or "").strip().lower()
                _wk = "comedy" if _rk in ("bakchodi", "comedy") \
                    else "shayari"
            elif channel in ("editing", "ramtech"):
                _wk = "reels"
            else:
                _wk = "reels" if _kind_l in ("reel", "reels", "") \
                    else _kind_l
            _week, _today = _nov_item_week(item)
            _seed = int(_hl.sha256(
                f"{_id}|{attempt}|{item.get('topic') or ''}"
                .encode("utf-8")).hexdigest()[:8], 16)
            _slot = (_seed + attempt * 13) % 997
            _used = _wq.used_topic_keys(state or {})
            _old_topic = str(item.get("topic") or "")
            if _old_topic:
                _used.add(_wq._topic_key(_old_topic))
            _gen = _wq._generate_job(
                channel, _wk, _week, _today, _slot, used_keys=_used)
            # scheduled_weekday/day bhi skip: novelty slot ghumta
            # number hai, usse bana din asal job ke din ko badal
            # kar use offday park kar deta tha (25 Dec slot-din).
            _skip = {"id", "channel", "generation_kind", "reel_kind",
                     "kind", "status", "generation_status", "script",
                     "seed_placeholder", "week_key", "requested_at",
                     "scheduled_weekday", "scheduled_day",
                     "destinations", "platform", "outputs",
                     "derivatives", "source", "rights", "lines"}
            for _k, _v in _gen.items():
                if _k not in _skip and _v not in (None, ""):
                    item[_k] = _v
            if item.get("topic") == _old_topic:
                item["topic"] = (str(item.get("topic") or "reel")
                                 + f" — naya angle {attempt}")
            for _k in ("generation_kind", "reel_kind", "kind"):
                if _gen.get(_k):
                    item[_k] = _gen[_k]
            item["script"] = ""
            for _k in ("lines", "lyrics", "lyrics_record"):
                item.pop(_k, None)
        except Exception:
            # Even if pool generation fails, make a new visual angle.
            _vis = str(item.get("image_prompt") or "").strip()
            if _vis:
                item["image_prompt"] = (
                    _vis + f", visual variation {attempt}")
            item["topic"] = (str(item.get("topic") or "reel")
                             + f" — naya angle {attempt}")
            item["script"] = ""
            for _k in ("lines", "lyrics", "lyrics_record"):
                item.pop(_k, None)
    else:
        _vis = str(item.get("image_prompt") or "").strip()
        if _vis:
            item["image_prompt"] = (
                _vis + f", visual variation {attempt}")
    for _k in ("snap_plan", "variety", "hook_line", "_hook",
               "rendered_effect", "audio", "preview_only",
               "approval_pending"):
        item.pop(_k, None)
    return True


def _nov_candidate_for(item, kind, ch):
    import novelty_integration as _ni
    _cf = _ni._candidate_fields(item, ch)
    return {
        "script": str(_cf.get("script") or ""),
        "visual": str(_cf.get("visual") or ""),
        "audio": str(_cf.get("audio") or ""),
        "hook": str(_cf.get("hook") or ""),
        "topic": str(_cf.get("topic") or ""),
        "title": str(_cf.get("title") or ""),
        "caption": str(_cf.get("caption") or ""),
        "cta": str(_cf.get("cta") or ""),
        "kind": str(kind or ""),
    }


def _commit_diversity_if_ran(state, run_item, result):
    """B1: diversity combination tabhi ledger mein jab asal
    generation photo/render tak gaya (manifest/review/file/done).
    Skip/block/quota-wait/script-fail par entry 0."""
    try:
        if not isinstance(result, dict):
            return False
        _ran = bool(
            result.get("photo_manifest") or result.get("visual_reviews")
            or result.get("file") or result.get("media_url")
            or str(result.get("generation_status") or "").lower()
            in ("done", "rendered"))
        if not _ran:
            return False
        import scene_diversity as _sd
        return _sd.commit_scene_diversity(
            state, (run_item or {}).get("scene_diversity"))
    except Exception:
        return False


def _prepare_run_item(item, state, kind, cid, prompt_history, hook_history):
    """Build the runner copy from item + live state histories."""
    run_item = dict(item)
    # C2: app se owner-approved pronunciation state par rehta hai;
    # job item mein merge karo taaki agla run wahi map use kare.
    _pa_state = state.get("pronunciation_approved") \
        if isinstance(state, dict) else None
    if isinstance(_pa_state, dict) and _pa_state:
        _pa_item = run_item.get("pronunciation_approved")
        run_item["pronunciation_approved"] = {
            **_pa_state,
            **(_pa_item if isinstance(_pa_item, dict) else {})}
    if kind == "photo_post" and not _photo_caption_lines(run_item):
        for _p in state.get("posts") or []:
            if isinstance(_p, dict) and _p.get("id") in (
                    item.get("post_id"), cid):
                for _f in ("lyrics", "lines", "script",
                           "lyrics_record", "caption"):
                    if _p.get(_f) and not run_item.get(_f):
                        run_item[_f] = _p[_f]
                break
    # 26 Dec quality learning: pichhli galtiyan / owner reject / winner
    # is job ke script prompt tak jaati hain (reel_factory.script_lines).
    try:
        import quality_learning as _ql
        _q_ch = _ql.normalize_channel(item.get("channel"))
        _q_dirs = list(_ql.directives_for(state, _q_ch))
        # 30 Dec jad: analytics_learning ke learningDirectives
        # state mein bante the par padhta koi nahi tha — views
        # seekh ka aadha loop kagazi tha. Ab woh bhi isi job ke
        # script directives mein judenge (dedupe + cap ke saath).
        _ld = state.get("learningDirectives") if isinstance(
            state, dict) else None
        _ld_dirs = _ld.get("directives") if isinstance(_ld, dict) else None
        if isinstance(_ld_dirs, list):
            for _d in _ld_dirs:
                if isinstance(_d, str) and _d.strip() and \
                        _d.strip()[:220] not in _q_dirs:
                    _q_dirs.append(_d.strip()[:220])
        if _q_dirs:
            run_item["quality_directives"] = _q_dirs[:6]
        _q_info = ((state.get("qualityLearning") or {}).get("channels")
                   or {}).get(_q_ch) if isinstance(state, dict) else None
        if isinstance(_q_info, dict) and isinstance(
                _q_info.get("next_action"), str) and _q_info["next_action"].strip():
            run_item["quality_next_action"] = _q_info["next_action"].strip()[:160]
    except Exception:
        pass  # C49:OPTIONAL-FEATURE
    if "photoPostSeenHashes" in state:
        _pp_seen = state.get("photoPostSeenHashes")
        run_item["_photo_post_seen_hashes"] = (
            list(_pp_seen) if isinstance(_pp_seen, list) else _pp_seen)
    run_item["_prompt_history"] = prompt_history
    # Run #78 design jad: generation se PEHLE history-aware scene
    # chunaav (cross-channel ledger), taaki same cheez bankar
    # similarity par na phanse. Regen par naya sanyog milega kyunki
    # pehla ledger mein reserve ho chuka hai.
    try:
        import scene_diversity as _sd
        # B1: prepare par reserve NAHI — skip/block/quota-wait job
        # ka combination nahi jalega. Asal run ke baad commit hoga.
        _div = _sd.pick_scene_diversity(
            state, item.get("channel"), kind, cid,
            topic=str(item.get("topic") or ""),
            attempt=int(item.get("novelty_variation") or 0)
            if isinstance(item.get("novelty_variation"), int)
            else 0, reserve=False)
        run_item["scene_diversity"] = _div
        run_item["scene_signature"] = _div["signature"]
        _salt = str(run_item.get("_photo_seed_salt") or "")
        run_item["_photo_seed_salt"] = (
            (_salt + "|" if _salt else "") + _div["seed_salt"])
    except Exception as _div_e:
        # Chup-chaap nahi: wajah item par dikhegi, similarity jaanch
        # baad mein sakht barkarar hai.
        run_item["scene_diversity_error"] = (
            f"{type(_div_e).__name__}: {_div_e}")[:300]
    _vh = state.get("framewalaHistory")
    if not isinstance(_vh, list):
        _vh = []
    run_item["variety_history"] = list(_vh)
    _el = state.get("effectCooldownLedger")
    run_item["effect_ledger"] = list(_el) if isinstance(_el, list) else []
    _sh = state.get("snapHistory")
    if not isinstance(_sh, list):
        _sh = []
    run_item["snap_history"] = list(_sh)
    _ch = item.get("channel")
    _suffix = f" | {supabase_sync.CHANNEL_NAMES.get(_ch, '')}"
    _title = str(item.get("title") or "")
    if not run_item.get("hook_line") and _title.endswith(_suffix) \
            and len(_title) > len(_suffix):
        run_item["_hook"] = {"hook_line": _title[:-len(_suffix)]}
    elif not run_item.get("hook_line"):
        _hh = hook_history.get(_ch) if isinstance(hook_history, dict) else None
        if isinstance(_hh, list):
            try:
                from hook_rotation import next_hook
                run_item["_hook"] = next_hook(
                    _ch, item.get("topic") or item.get("title") or "reel",
                    history=_hh, seed=f"job:{cid}")
            except Exception:
                pass  # C49:OPTIONAL-IMPORT
    return run_item


def run_queued_jobs(state, out_dir, env=None, runners=None, uploader=None,
                    limit=None, on_status=None):
    import re as _re
    if not isinstance(state, dict):
        state = {}
    _env_origin = env
    if env is None:
        env = dict(os.environ)  # purana contract: env na mile toh asal env
    elif isinstance(env, dict):
        pass
    elif hasattr(env, "keys"):  # os.environ Mapping hai, dict nahi —
        env = dict(env)          # pehle env={} ho jata tha, saari key gayab
    else:
        env = {}
    # Guarantee2-C: copy mein likha deadline epoch / songs-carry
    # pass-2 tak pahunchta hi nahi tha (pass-2 naya deadline clock
    # + dusra gaana cap se bahar). Asal mapping mein wapas likho.
    def _env_writeback(_k, _v):
        for _tgt in (_env_origin, env):
            try:
                if _tgt is not None and hasattr(_tgt, "__setitem__"):
                    _tgt[_k] = _v
            except Exception:
                pass  # C49:OPTIONAL-FEATURE
    ALLOWED = {"done", "blocked", "queued", "waiting", "failed", "rendered",
               "running", "uploaded", "WAITING_FOR_FREE_GPU",
               "WAITING_FOR_FREE_QUOTA", "waiting_for_free_gpu",
               "waiting_for_free_quota", "WAITING_FOR_LYRICS",
               "WAITING_FOR_VOCAL_REVIEW", "WAITING_FOR_LYRIC_ALIGNMENT",
               "QA_FAILED", "WAITING_FOR_MEDIA_REVIEW"}  # asal lifecycle

    def _safe_url(u):
        if not isinstance(u, str):
            return ""
        s = u.strip()
        if not s.startswith("https://") or "@" in s:
            return ""
        return s

    def _redact(s):
        try:
            txt = s if isinstance(s, str) else ("" if s is None else str(s))
            txt = _re.sub(r"(sk-[A-Za-z0-9_-]+)", "[REDACTED]", txt)
            txt = _re.sub(r"(Bearer\s+\S+)", "[REDACTED]", txt)
            txt = _re.sub(r"(api_key[=:]\s*\S+)", "api_key=[REDACTED]", txt)
            txt = _re.sub(r"(token[=:]\s*\S+)", "token=[REDACTED]", txt)
            txt = _re.sub(r"(password[=:]\s*\S+)", "password=[REDACTED]", txt)
            txt = _re.sub(r"(secret[=:]\s*\S+)", "secret=[REDACTED]", txt)
            return txt
        except Exception:
            return ""

    def _safe_artifact(a):
        return "" if a is None else os.path.basename(str(a))

    def _song_summary(so):
        out = {}
        if not isinstance(so, dict):
            return out
        for k, v in so.items():
            if not isinstance(v, dict) or not v.get("artifact"):
                continue
            inner = {}
            for kk in ("platform", "kind", "aspect", "width", "height",
                       "artifact", "bytes", "duration_sec", "sha256",
                       "asset_id", "media_url", "upload_status", "ok",
                       "remote_verified", "remote_size", "media_bucket",
                       "media_path"):
                val = v.get(kk)
                if kk == "media_url":
                    val = _safe_url(val)
                if kk == "artifact":
                    val = _safe_artifact(val)
                inner[kk] = val
            out[k] = inner
        return out

    def _photo_proof_summary(manifest):
        if not isinstance(manifest, list):
            return []
        proof = []
        for entry in manifest:
            if not isinstance(entry, dict):
                proof.append({})
                continue
            proof.append({
                "line_id": entry.get("line_id"),
                "status": entry.get("status"),
                "route": entry.get("route"),
                "provider": entry.get("provider"),
                "model": entry.get("model"),
                "sha256": entry.get("sha256"),
                "prompt_sha256": entry.get("prompt_sha256"),
                "reason_code": entry.get("reason_code") or "",
            })
        return proof

    def _visual_reviews_summary(reviews):
        if not isinstance(reviews, list):
            return []
        out = []
        for r in reviews[:64]:
            if not isinstance(r, dict):
                continue
            out.append({**{k: r.get(k) for k in (
                "line_id", "image_sha256", "route", "subject_match",
                "photorealistic", "detail_ok", "natural_appearance",
                "anatomy_ok", "text_free", "face_status")},
                "reason": str(r.get("reason") or "")[:240]})
        return out

    def _row(cid, container, kind, status, error="", channel=None,
             media_url="", thumb_url="", artifact="", route="",
             media_note="", song_outputs=None, note="", lifecycle=None,
             probe=None, quality=None, qa=None, vocal_verified=None,
             lyric_alignment_verified=None, snap_plan=None,
             variety=None, on_status_error="", song_wait_status="",
             vocal_qa=None, upload_status=None,
             package_ready=None, remote_verified=None,
             approval_pending=None, preview_only=None,
             ready_blocked_wajah="", photo_proof=None,
             visual_reviews=None, preview_upload_error="",
             attempts=None, retry_count=None, thumbnail_sha256="",
             provider_calls=None,
             thumbnail_path="", thumbnail_error="", audio_url="",
             reason_code="", limit_wajah=""):
        if song_outputs is None:
            song_outputs = {}
        if lifecycle is None:
            lifecycle = "blocked" if status == "blocked" else status
        return {
            "id": cid, "container": container, "channel": channel,
            "kind": kind,
            "generation_kind": (
                "song_reel" if str(cid or "").startswith("snap-song-")
                or str(kind or "").lower() in ("song", "song_master")
                else kind),
            "reel_kind": (
                "song" if str(cid or "").startswith("snap-song-")
                or str(kind or "").lower() in ("song", "song_master")
                else ""),
            "generation_status": status,
            "generation_lifecycle": lifecycle,
            "media_url": _safe_url(media_url),
            "thumbnail_url": _safe_url(thumb_url),
            "thumbnail_sha256": thumbnail_sha256 or "",
            "thumbnail_path": thumbnail_path or "",
            "thumbnail_error": _redact(thumbnail_error or ""),
            "audio_url": _safe_url(audio_url),
            "artifact": _safe_artifact(artifact),
            "route": route or "",
            "error": _redact(error or ""),
            "media_note": _redact(media_note or ""),
            "song_outputs": song_outputs,
            "photo_proof": photo_proof if isinstance(photo_proof, list) else [],
            # Run #48/49 jad: gate summary mein visual_reviews
            # maangta tha par _row use daalta hi nahi tha, isliye
            # snap/song reviewable kabhi ho hi nahi sakte the.
            "visual_reviews": _visual_reviews_summary(visual_reviews),
            "note": _redact(note or ""),
            # WP10: saboot summary tak — probe/quality/qa/flags/plan
            "probe": probe if isinstance(probe, dict) else None,
            "quality": quality if isinstance(quality, dict) else None,
            "qa": qa if isinstance(qa, dict) else None,
            "vocal_verified": vocal_verified
            if isinstance(vocal_verified, bool) else None,
            "lyric_alignment_verified": lyric_alignment_verified
            if isinstance(lyric_alignment_verified, bool) else None,
            "snap_plan": dict(snap_plan)
            if isinstance(snap_plan, dict) else None,
            "variety": variety if isinstance(variety, dict) else None,
            "on_status_error": _redact(on_status_error or ""),
            "song_wait_status": song_wait_status or "",
            "vocal_qa": vocal_qa if isinstance(vocal_qa, dict) else None,
            "upload_status": upload_status,
            "package_ready": package_ready
            if isinstance(package_ready, bool) else None,
            "remote_verified": remote_verified
            if isinstance(remote_verified, bool) else None,
            "approval_pending": bool(approval_pending),
            "preview_only": bool(preview_only),
            "ready_blocked_wajah": _redact(ready_blocked_wajah or ""),
            "preview_upload_error": _redact(
                preview_upload_error or ""),
            # Teesri trial: attempts summary tak nahi jaate the,
            # ledger har job par sirf 1 ginta tha (asal call
            # kahin zyada). Sirf route/ok rakho, wajah scrub.
            "attempts": [
                {"route": str(a.get("route") or "")[:80],
                 "ok": bool(a.get("ok")),
                 "provider_call": 1 if a.get("provider_call") == 1 else 0}
                for a in attempts
                if isinstance(a, dict) and a.get("route")]
            if isinstance(attempts, list) else [],
            "provider_calls": {
                k: int(v) for k, v in (provider_calls or {}).items()
                if k in ("kaggle", "hf_zerogpu")
                and isinstance(v, (int, float)) and v > 0}
            if isinstance(provider_calls, dict) else {},
            "reason_code": reason_code or (
                classify_reason(error, status)[0]
                if status not in ("done", "queued") else
                ("LIMIT" if limit_wajah else "")),
            "limit_wajah": limit_wajah or "",
            "retry_count": retry_count
            if isinstance(retry_count, int)
            and not isinstance(retry_count, bool) else 0,
        }

    try:
        import snap_engine
        _limits = snap_engine.nightly_limits(env)
    except Exception:
        _limits = {}
    if not isinstance(_limits, dict):
        _limits = {}

    def _clamp_int(v, default, lo, hi):
        try:
            if isinstance(v, bool) or v is None:
                return default
            n = int(float(v))
            if n < lo:
                return default
            if n > hi:
                return hi
            return n
        except Exception:
            return default

    total_def = _clamp_int(_limits.get("total"), 3, 0, 10000)
    pc_def = 2
    per_channel = {}
    pc_raw = _limits.get("per_channel")
    if isinstance(pc_raw, dict):
        for k, v in pc_raw.items():
            per_channel[k] = _clamp_int(v, 2, 0, 1000)
    total_limit = (_clamp_int(limit, total_def, 0, 10000)
                   if limit is not None else total_def)

    try:
        _raw = env.get("ACE_SONGS_PER_NIGHT")
        if isinstance(_raw, bool):
            raise ValueError
        song_cap = int(float(_raw)) if _raw is not None else 1
        if song_cap < 0:
            song_cap = 1
        elif song_cap > 3:
            song_cap = 3
    except Exception:
        song_cap = 1

    _queue_error = ""
    try:
        queued = supabase_sync.find_queued_jobs(state)
    except Exception as _qe:
        queued = []
        _queue_error = f"find_queued_jobs fail: {type(_qe).__name__}"
    if not isinstance(queued, list):
        queued = []

    import datetime as _dt_priority
    _ist_priority = _dt_priority.timezone(
        _dt_priority.timedelta(hours=5, minutes=30))
    _iso_priority = _dt_priority.datetime.now(
        _ist_priority).isocalendar()
    _cur_week_priority = (
        f"{int(_iso_priority[0])}-W{int(_iso_priority[1]):02d}")

    # Shared old-week predicate (weekly_queue) — malformed hafta
    # purana nahi, aane wala hafta purana nahi. Import fail par
    # purani sakht != kasauti (fail-closed, quota surakshit).
    try:
        import weekly_queue as _wq_week
        _item_week = _wq_week.item_week_key
        _week_relation = _wq_week.week_relation
    except Exception:
        def _item_week(it):
            wk = str(it.get("week_key") or "").strip()
            if wk:
                return wk
            m = _re.search(r"(20\d{2}-W\d{2})",
                           str(it.get("id") or ""))
            return m.group(1) if m else ""

        def _week_relation(it, cur):
            wk = _item_week(it)
            if not wk:
                return "unknown"
            return "current" if wk == cur else "old"

    def _prio(e):
        # Current-week ke asal weekly jobs (song/snap/editing/ramtech)
        # pehle — warna test-reel/photo_post/purana W51 backlog slot
        # kha jata tha aur W52 media banti hi nahi thi (run #63).
        # Guarantee2-C: gaano ke beech current-week gaana sabse
        # pehle — manual/anjaan-hafta gaana song_cap (1/raat) kha
        # kar weekly gaana bhukha nahi rakhega.
        try:
            if not isinstance(e, dict) or not isinstance(e.get("item"), dict):
                return (6, 0)
            it = e["item"]
            i = str(it.get("id") or "")
            kind = str(it.get("generation_kind") or it.get("kind")
                       or "").strip().lower()
            if (i.startswith("song-reel-") or i.startswith("snap-song-")
                    or kind in ("song", "song_reel", "song_master",
                                "song_video", "gaana_video", "gaana",
                                "audio", "ace")
                    or str(it.get("reel_kind") or "").strip().lower()
                    == "song"):
                _rel = _week_relation(it, _cur_week_priority)
                return (0, 0 if _rel == "current"
                        else 2 if _rel in ("old", "future") else 1)
            if i.startswith("test-reel-"):
                return (2, 0)
            if kind in ("photo_post", "photo-post"):
                return (3, 0)
            if _week_relation(it, _cur_week_priority) in (
                    "old", "future"):
                return (7, 0)
            if it.get("seed_placeholder"):
                return (1, 0)
            return (4, 0)
        except Exception:
            return (6, 0)
    queued.sort(key=_prio)
    # Run #66 jad: ye channel-blind tha — ek channel ka queued
    # core har channel ka test-reel skip kar deta tha, missing-core
    # channel bhukha reh jata tha. Ab per-channel set; test-reel
    # sirf usi channel ke queued core par skip hoga. (queued list
    # find_queued_jobs se aati hai — sirf queued status wale.)
    _core_channels = {
        str(e["item"].get("channel") or "").strip().lower()
        for e in queued
        if isinstance(e, dict) and isinstance(e.get("item"), dict)
        and e["item"].get("seed_placeholder") is True
        and not str(e["item"].get("id") or "").startswith("test-reel-")
        and str(e["item"].get("generation_kind")
                or e["item"].get("kind") or "").strip().lower()
        not in ("photo_post", "photo-post")
        and _item_week(e["item"]) == _cur_week_priority}

    # Phase-6 worker_router wiring — flag exact "true" par hi; OFF par
    # zero behaviour change. Router lease bhi leta hai (real items par).
    _router_selected = None
    _router_versions = {}
    if env.get("WORKER_ROUTER_ENABLED") == "true":
        try:
            import worker_router as _wr
            import channel_manifest as _cmq
            _quota = _cmq.nightly_quota(env)
            _view = {"generation_jobs": [
                e["item"] for e in queued
                if isinstance(e, dict) and isinstance(e.get("item"), dict)],
                "posts": state.get("posts") or []}
            _sel, _skip, _meta = _wr.select_jobs_for_night(
                _view, _quota, env=env,
                workers=["nightly"])
            _router_selected = {
                str(j.get("id") or j.get("job_id"))
                for j in _sel if isinstance(j, dict)}
            # Lease fencing ke liye acquire ke baad wala version.
            _router_versions = {
                str(j.get("id") or j.get("job_id")): j.get("version")
                for j in _sel if isinstance(j, dict)}
            # Nightly report ko router quotas/conflicts (batch16):
            # nightly* key CAS rebase mein local jeet-ta hai.
            if isinstance(state, dict):
                state["nightlyRouterSelections"] = {
                    "quotas": (_meta or {}).get("quotas") or _quota,
                    "usage": (_meta or {}).get("usage") or {},
                    "conflicts": (_meta or {}).get("conflicts") or [],
                    "selected": sorted(_router_selected)}
        except Exception:
            _router_selected = set()  # flag ON + router fail = fail-closed
            if isinstance(state, dict):
                state["nightlyRouterSelections"] = {
                    "quotas": {}, "usage": {},
                    "conflicts": [{"reason": "router_fail"}],
                    "selected": []}

    try:
        prompt_history, hook_history = supabase_sync.extract_histories(state)
    except Exception:
        prompt_history, hook_history = {}, {}
    if not isinstance(prompt_history, (list, dict)):
        prompt_history = []
    if not isinstance(hook_history, dict):
        hook_history = {}
    for hh in (prompt_history, hook_history):
        if isinstance(hh, dict):
            for k in hh:
                if not isinstance(hh[k], list):
                    hh[k] = []

    seen = set()
    summary = []
    if _queue_error:
        summary.append(_row("", "", None, "blocked", _queue_error))
    _total_run = 0
    _ch_run = {}
    _songs_run = 0
    # Teesri trial: main step 75min kill par summary gayab +
    # ACE dobara gaana banata tha. Deadline se pehle rukho,
    # baaki job queued saaf wajah ke saath. Hard cap reserved
    # samet -- limit=4 par 6 job chal jate the (mock sabit).
    import time as _time_mod
    _deadline_s = None
    try:
        # Final jaanch: doosra pass naya deadline clock shuru
        # karta tha (step-kill se aage). Absolute epoch env se
        # dono pass ek hi deadline baant-te hain.
        _epoch = float(env.get("GENERATION_DEADLINE_EPOCH") or 0)
        if _epoch > 0:
            _deadline_s = _time_mod.monotonic() + max(
                0.0, _epoch - _time_mod.time())
        else:
            _dl_min = float(
                env.get("GENERATION_DEADLINE_MINUTES") or 0)
            if _dl_min > 0:
                _deadline_s = _time_mod.monotonic() + _dl_min * 60
                _env_writeback(
                    "GENERATION_DEADLINE_EPOCH",
                    str(_time_mod.time() + _dl_min * 60))
    except Exception:
        _deadline_s = None
    try:
        _songs_run = int(env.get("_SONGS_RUN_CARRY") or 0)
    except Exception:
        _songs_run = 0
    try:
        _hard_cap = int(float(env.get(
            "GENERATION_HARD_CAP") or (total_limit + 2)))
    except Exception:
        _hard_cap = total_limit + 2
    _hard_cap = max(_hard_cap, total_limit, 1)
    _ran_total = 0

    for entry in queued:
        try:
            if not isinstance(entry, dict):
                summary.append(_row("", "", None, "blocked",
                                    "malformed queue entry"))
                continue
            item = entry.get("item")
            container = entry.get("container")
            if not isinstance(item, dict):
                summary.append(_row("", container, None, "blocked",
                                    "missing item dict"))
                continue
            cid = str(item.get("id") or "")
            if cid in seen:
                summary.append(_row(cid, container, None, "blocked",
                                    "duplicate job id"))
                continue
            seen.add(cid)
            # Run #68 jad: purane/aane wale hafte ka queued job
            # seed_placeholder False hone ke baad bhi chal jata tha.
            # Week skip ab har item par hai (shared week_relation).
            _rel_skip = _week_relation(item, _cur_week_priority)
            if _rel_skip in ("old", "future"):
                summary.append(_row(
                    cid, container, None, "queued",
                    (f"purana hafta job ({_item_week(item)}) — "
                     "aaj ke kaam ke liye nahi, skip"
                     if _rel_skip == "old" else
                     f"aane wala hafta job ({_item_week(item)}) — "
                     "apne hafte tak tentative, skip"),
                    channel=item.get("channel")))
                continue
            # Current-week real weekly jobs maujood hon toh test-reel
            # helper slot/quota na khaye (run #63 jad).
            if (cid.startswith("test-reel-")
                    and str(item.get("channel") or "").strip().lower()
                    in _core_channels):
                summary.append(_row(
                    cid, container, None, "queued",
                    "current-week real weekly jobs maujood — "
                    "test-reel skip", channel=item.get("channel")))
                continue
            # Phase-6 WAITING_FOR_LYRICS skip guard: lyrics bina runner
            # bilkul nahi chalega (find_queued pehle hi rokta hai, ye
            # dusri deewaar hai).
            if item.get("generation_status") == "WAITING_FOR_LYRICS" or \
                    item.get("status") == "WAITING_FOR_LYRICS" or \
                    item.get("song_wait_status") == "WAITING_FOR_LYRICS":
                summary.append(_row(
                    cid, container, None, "WAITING_FOR_LYRICS",
                    "gaane ke lyrics nahi — WAITING_FOR_LYRICS, "
                    "runner nahi chalaya", channel=item.get("channel"),
                    song_wait_status="WAITING_FOR_LYRICS"))
                continue
            if _router_selected is not None and cid not in _router_selected:
                summary.append(_row(
                    cid, container, None, "queued",
                    "worker_router quota/lease — agle nightly mein chalega",
                    channel=item.get("channel")))
                continue
            try:
                kind = job_kind(item)
            except Exception:
                kind = None
            if kind is None:
                summary.append(_row(cid, container, None, "blocked",
                                    "ajnabee generation kind — blocked"))
                continue
            ch = item.get("channel")
            if ch not in supabase_sync.CHANNEL_NAMES:
                summary.append(_row(cid, container, kind, "blocked",
                                    f"channel galat/khaali: {ch!r} — "
                                    "snap fallback band, blocked",
                                    channel=ch))
                continue

            is_song = kind == "song" or (
                kind == "reel" and (
                    str(item.get("reel_kind") or "").lower() == "song"
                    or str(item.get("generation_kind") or "").lower() in
                    ("song_reel", "song_video", "gaana_video")))

            _ch_lim = per_channel.get(ch, pc_def)
            # Haath-queue kiya kaam (gaana/photo/test/manual) din ke
            # seed cadence mein nahi atkega; per-channel seema sirf
            # seed_placeholder par hai. Kul seema sab par rahegi.
            _manual = not item.get("seed_placeholder")
            _reserved_seed = (
                item.get("seed_placeholder") is True
                or kind in ("photo_post", "photo-post")
                or is_song
                or str(cid).startswith("test-reel-"))
            _need_min = (song_reserve_minutes(env) if is_song else
                         20 if kind == "agnes_video" else
                         12 if kind in ("reel", "template") else 5)
            _deadline_hit = (
                _deadline_s is not None
                and _time_mod.monotonic() + _need_min * 60
                >= _deadline_s)
            if (_deadline_hit
                or _ran_total >= _hard_cap
                or (not _reserved_seed
                 and (total_limit == 0
                      or _total_run >= total_limit))
                or (not _manual
                    and kind not in ("photo_post", "photo-post")
                    and _ch_run.get(ch, 0) >= _ch_lim)
                or (is_song and _songs_run >= song_cap)):
                if _deadline_hit:
                    _why = ("generation deadline poora -- step kill "
                            "se pehle roka, agle nightly mein chalega")
                elif _ran_total >= _hard_cap:
                    _why = (f"hard cap {_hard_cap} job poora -- "
                            "agle nightly mein chalega")
                elif is_song and _songs_run >= song_cap:
                    _why = (f"ek raat mein {song_cap} gaana ki seema "
                            "(ACE_SONGS_PER_NIGHT, HF ZeroGPU quota) — "
                            "agle nightly mein chalega")
                else:
                    _why = (f"raat ki seema (kul {total_limit}, "
                            f"{ch} {_ch_lim}) — agle nightly mein chalega")
                summary.append(_row(cid, container, kind, "queued",
                                    _why, channel=ch,
                                    reason_code="LIMIT",
                                    limit_wajah=_why))
                continue

            if ch == "ramtech":
                try:
                    import ramtech_p0 as _rp
                    _ensure_ramtech_concept_fields(item)
                    _g = _rp.gate(item)
                    if not (isinstance(_g, dict)
                            and _g.get("ok") is True):
                        _g_why = _g.get("wajah") if isinstance(
                            _g, dict) else "ramtech P0 gate blocked"
                        _g_res = {"generation_status": "blocked",
                                   "kind": kind,
                                   "generation_error": str(_g_why),
                                   "generation_note": "HOLD concept"
                                   if isinstance(_g, dict) and _g.get(
                                       "status") == "hold" else "gate"}
                        try:
                            supabase_sync.apply_job_result(
                                state, cid, _g_res)
                        except Exception as _c49_exc:
                            print('[c49] best-effort sync/manifest fail: '
                                  + type(_c49_exc).__name__)
                        summary.append(_row(
                            cid, container, kind, "blocked",
                            str(_g_why), channel=ch,
                            note=_g_res["generation_note"],
                            lifecycle="blocked"))
                        continue
                except Exception as _g_e:
                    summary.append(_row(cid, container, kind, "blocked",
                                        f"ramtech P0 gate error: {_g_e}",
                                        channel=ch))
                    continue

            try:
                import channel_manifest as _cm
                _lyr = item.get("lyrics") or item.get("lines") or ""
                if isinstance(_lyr, (list, tuple)):
                    _lyr = " ".join(str(x) for x in _lyr)
                _vis = (item.get("visual_prompt") or item.get("image_prompt")
                        or item.get("visual_source") or item.get("style")
                        or item.get("recipe") or item.get("thumbnail_title")
                        or "")
                if isinstance(_vis, (dict, list)):
                    _vis = json.dumps(_vis, sort_keys=True,
                                      ensure_ascii=False)
                _aud = (item.get("audio_prompt") or item.get("musicSource")
                        or item.get("music_source") or item.get("voice")
                        or "")
                if isinstance(_aud, (dict, list)):
                    _aud = json.dumps(_aud, sort_keys=True,
                                      ensure_ascii=False)
                # Run #51: candidate field ek hi source se --
                # seed placeholder script/title novelty candidate
                # nahi hai (legacy takraav), aur commit par
                # candidate_kwargs reserve wale sig se mel khana
                # chahiye, warna "script_sig disagrees" blocked.
                import novelty_integration as _ni
                import datetime as _dt_ni
                _regen_limit = 2 if is_song else 3
                _reserve_attempt = 0
                _nov_blocked = False
                _nov_why = ""
                while True:
                    _nov_cand = _nov_candidate_for(item, kind, ch)
                    # Phase-3: gate + near-dup + reservation ek saath;
                    # ramtech privacy gate upar pehle chal chuka hai.
                    _nov_now = _dt_ni.datetime.now(
                        _dt_ni.timezone.utc).isoformat()
                    _nov_res = _ni.reserve_before_generation(
                        state, item, ch, str(cid), _nov_now,
                        ttl_seconds=21600)
                    if (isinstance(_nov_res, dict)
                            and _nov_res.get("ok") is True):
                        break
                    _nov_why = (_nov_res.get("message")
                                or _nov_res.get("wajah")
                                or _nov_res.get("verdict")
                                or "novelty gate fail/closed") \
                        if isinstance(_nov_res, dict) \
                        else "novelty gate fail/closed"
                    # Novelty block par naya unseen content banao aur
                    # usi strict gate se dobara reserve karo. Gate
                    # kam nahi hota; seema ke baad blocked.
                    _nxt = _reserve_attempt + 1
                    if _nxt < _regen_limit and _fresh_regen_item(
                            item, ch, kind, _nxt, state):
                        _reserve_attempt = _nxt
                        continue
                    if _reserve_attempt > 0:
                        _nov_why = (
                            "novelty block ke baad fresh content ka "
                            "reserve bhi fail: " + str(_nov_why))
                    # Fresh regen ke baad bhi takkar: hard-block nahi,
                    # queued -- agla run naya content lekar resume
                    # karega (waiting auto-resume nahi hota). Gate
                    # is run mein reviewable reel bina pass nahi
                    # hoga, wajah saaf rahegi.
                    # A37: wahi takraav har run dohraaye toh owner
                    # loop — 2 run baad blocked + owner wajah,
                    # teesra run quota nahi jalayega.
                    _nb_count = item.get("novelty_block_count")
                    _nb_count = _nb_count if isinstance(
                        _nb_count, int) and not isinstance(
                        _nb_count, bool) else 0
                    _nb_sig = str(item.get("novelty_block_sig") or "")
                    _cur_sig = str(_nov_why)[:120]
                    _nb_count = _nb_count + 1 if _nb_sig == _cur_sig \
                        else 1
                    item["novelty_block_count"] = _nb_count
                    item["novelty_block_sig"] = _cur_sig
                    if _nb_count >= 2:
                        _owner_why = (
                            "owner review: novelty takraav "
                            f"{_nb_count} run se wahi hai, khud "
                            "dekho — " + str(_nov_why)[:400])
                        try:
                            supabase_sync.apply_job_result(
                                state, cid,
                                {"generation_status": "blocked",
                                 "generation_error": _owner_why,
                                 "reason_code": "OWNER_REVIEW"})
                        except Exception as _c49_exc:
                            print('[c49] best-effort sync/manifest fail: '
                                  + type(_c49_exc).__name__)
                        summary.append(_row(
                            cid, container, kind, "blocked",
                            _owner_why, channel=ch,
                            reason_code="OWNER_REVIEW"))
                    else:
                        try:
                            supabase_sync.apply_job_result(
                                state, cid,
                                {"generation_status": "queued",
                                 "generation_error":
                                 str(_nov_why)[:600],
                                 "reason_code": "NOVELTY_BLOCK"})
                        except Exception as _c49_exc:
                            print('[c49] best-effort sync/manifest fail: '
                                  + type(_c49_exc).__name__)
                        summary.append(_row(
                            cid, container, kind, "queued",
                            str(_nov_why), channel=ch,
                            reason_code="NOVELTY_BLOCK"))
                    _nov_blocked = True
                    break
                if _nov_blocked:
                    continue
            except Exception as _nov_e:
                try:
                    supabase_sync.apply_job_result(
                        state, cid,
                        {"generation_status": "blocked",
                         "generation_error":
                         f"novelty gate error: {_nov_e}"[:600]})
                except Exception as _c49_exc:
                    print('[c49] best-effort sync/manifest fail: '
                          + type(_c49_exc).__name__)
                summary.append(_row(cid, container, kind, "blocked",
                                    f"novelty gate error: {_nov_e}",
                                    channel=ch))
                continue

            safe = _re.sub(r"[^A-Za-z0-9_-]", "_", cid) if cid else ""
            if not safe:
                safe = "job"
            job_dir = os.path.join(out_dir, safe)

            run_item = _prepare_run_item(
                item, state, kind, cid, prompt_history, hook_history)

            _on_status_error = ""
            try:
                supabase_sync.mark_job_running(state, cid)
            except Exception as _c49_exc:
                print('[c49] best-effort sync/manifest fail: '
                      + type(_c49_exc).__name__)
            if on_status:
                try:
                    on_status(state)
                except Exception as _ose:
                    _on_status_error = _redact(
                        f"{type(_ose).__name__}: {_ose}")[:200]

            _ran_total += 1
            if not _reserved_seed:
                _total_run += 1
            # 4th trial C1: photo_post seed usi channel ke reel
            # seed ko per-channel cap (1) se hara deta tha — roz
            # 3 video ki jagah 2 video + 1 photo banta tha.
            # Photo post video cap se alag ginega.
            if item.get("seed_placeholder") and kind not in (
                    "photo_post", "photo-post"):
                _ch_run[ch] = _ch_run.get(ch, 0) + 1
            if is_song:
                _songs_run += 1
                try:
                    _env_writeback("_SONGS_RUN_CARRY",
                                   str(_songs_run))
                except Exception:
                    pass  # C49:OPTIONAL-FEATURE

            try:
                result = run_job(run_item, job_dir, env=env,
                                 runners=runners, uploader=uploader)
            except Exception as _je:
                result = {"generation_status": "blocked",
                          "generation_error": f"run_job fail: {_je}"}
            if not isinstance(result, dict):
                result = {"generation_status": "blocked",
                          "generation_error": "run_job returned non-dict"}
            st = result.get("generation_status")
            if st not in ALLOWED:
                result["generation_error"] = f"ajnabee generation_status '{st}' blocked"
                st = "blocked"
            result["generation_status"] = st
            _commit_diversity_if_ran(state, run_item, result)

            # Worker-lease fencing (batch16, sirf router ON par):
            # run ke beech lease kisi aur ne le liya ho (owner ya
            # version badla) toh purana result state par nahi
            # chadhega. Sirf expiry guzar jana takeover nahi hai —
            # lambi generation ka result isiliye nahi phenka jata.
            _fence_ok = True
            if _router_selected is not None and cid in _router_versions:
                if item.get("lease_owner") != "nightly" or \
                        item.get("version") != _router_versions[cid]:
                    _fence_ok = False
                    result = {"generation_status": "blocked",
                              "generation_error":
                              "worker lease fencing: lease badal gaya "
                              "— purana result commit band"}
                    st = "blocked"
            _effect_ledger_before = None
            _effect_ledger_was_present = False
            _effect_recorded = False
            _rendered_effect = result.get("rendered_effect")
            if _fence_ok and ch == "editing" and st == "done" \
                    and _rendered_effect is not None:
                _effect_ledger_was_present = (
                    "effectCooldownLedger" in state)
                _effect_ledger_before = _copy.deepcopy(
                    state.get("effectCooldownLedger"))
                try:
                    import effect_registry as _er
                    _er.record_rendered_effect(
                        state, _rendered_effect, job_id=str(cid))
                    _effect_recorded = True
                except Exception as _effect_error:
                    if _effect_ledger_was_present:
                        state["effectCooldownLedger"] = (
                            _effect_ledger_before)
                    else:
                        state.pop("effectCooldownLedger", None)
                    result["generation_status"] = "blocked"
                    result["generation_error"] = (
                        "FrameWala rendered-effect ledger commit failed: "
                        + _redact(
                            f"{type(_effect_error).__name__}: "
                            f"{_effect_error}")[:600])
                    st = "blocked"
            if _fence_ok:
                try:
                    supabase_sync.apply_job_result(state, cid, result)
                except Exception:
                    if _effect_recorded:
                        if _effect_ledger_was_present:
                            state["effectCooldownLedger"] = (
                                _effect_ledger_before)
                        else:
                            state.pop("effectCooldownLedger", None)
                    result = {"generation_status": "blocked",
                              "generation_error": "apply_job_result failed"}
                    st = "blocked"
            if _router_selected is not None:
                try:
                    import worker_lease as _wl
                    _wl.release_lease(
                        state, cid, "nightly",
                        expected_version=_router_versions.get(cid)
                        if cid in _router_versions else None)
                except Exception:
                    pass  # C49:OPTIONAL-IMPORT

            try:
                snap_plan = result.get("snap_plan") or run_item.get(
                    "snap_plan") or {}
                if isinstance(snap_plan, dict) and snap_plan.get(
                        "combo_key") and st == "done":
                    import snap_engine as _se
                    _se.append_history(state, snap_plan)
            except Exception:
                pass  # C49:OPTIONAL-IMPORT
            try:
                variety = result.get("variety") or run_item.get(
                    "variety") or {}
                if isinstance(variety, dict) and variety.get(
                        "recipe") and st == "done":
                    import effect_recipe
                    effect_recipe.append_history(state, variety["recipe"])
                    # Phase B: 50-cooldown ledger mein effect darj
                    try:
                        import effect_registry as _er
                    except ImportError:
                        from pipeline import effect_registry as _er
                    _er.record_effect_use(
                        state, variety["recipe"]["effect"],
                        style=variety.get("style"),
                        combo_key=variety["recipe"].get("combo_key"),
                        job_id=cid)
                    _posts = state.get("posts") or []
                    if not isinstance(_posts, list):
                        _posts = []
                    post = next((p for p in _posts
                                 if isinstance(p, dict) and p.get("id")
                                 in (cid, item.get("post_id"))), {})
                    effect_recipe.record_snapshot(
                        state, variety["recipe"], {
                            "views": post.get("views") if isinstance(
                                post, dict) else None,
                            "likes": post.get("likes") if isinstance(
                                post, dict) else None,
                            "shares": post.get("shares") if isinstance(
                                post, dict) else None,
                            "retention": post.get("retention") if isinstance(
                                post, dict) else None})
            except Exception:
                pass  # C49:OPTIONAL-IMPORT

            if st == "done":
                # batch15 media/audio perceptual novelty gate —
                # asset_registry register se PEHLE, repeat par blocked/
                # waiting (waiting par reservation rakha jata hai)
                _mg = _media_audio_novelty_gate(
                    state, result, ch, cid, kind, env=env)
                if not _mg.get("ok"):
                    # Run #57: novelty block terminal tha. Ab naya
                    # content banao, strict gate se dobara reserve +
                    # render karo. Gate kam nahi hota; seema ke baad
                    # blocked. Rejected media kabhi READY nahi.
                    import novelty_integration as _ni_m
                    import datetime as _dt_m
                    _first_why = (_mg.get("wajah")
                                  or "media/audio novelty gate fail")
                    _last_why = _first_why
                    _rc0 = item.get("retry_count")
                    _rc0 = _rc0 if isinstance(_rc0, int) and not \
                        isinstance(_rc0, bool) and _rc0 >= 0 else 0
                    _nv0 = item.get("novelty_variation")
                    _nv0 = _nv0 if isinstance(_nv0, int) and not \
                        isinstance(_nv0, bool) and _nv0 >= 0 else 0
                    _attempt = max(_rc0, _nv0)
                    _regen_limit = 2 if is_song else 3
                    if str(_mg.get("status") or "").upper() == \
                            "WAITING_FOR_MEDIA_REVIEW":
                        # Run #78: review-band (distance 15, duplicate
                        # nahi) par purana retry_count maxed tha, regen
                        # hua hi nahi aur item waiting atak gaya. Band
                        # dheela nahi: is run mein ek scene-badla regen
                        # pakka milega, phir bhi mile toh owner review.
                        _regen_limit = max(_regen_limit, _attempt + 2)
                    _retry_ok = False
                    _retry_non_done = False
                    _attempted_regen = False

                    if _attempt + 1 < _regen_limit:
                        # Purana verified media review ke liye bacha rahe,
                        # par READY/approval se turant hata do.
                        try:
                            _pend = dict(result)
                            _pend["generation_status"] = "WAITING_FOR_MEDIA_REVIEW"
                            _pend["generation_error"] = _first_why
                            if (_pend.get("remote_verified") is True
                                    and isinstance(_pend.get("media_url"), str)
                                    and _pend["media_url"].startswith("https://")
                                    and re.fullmatch(
                                        r"sha256-[0-9a-f]{64}",
                                        str(_pend.get("media_sha256") or ""))):
                                _pend["preview_only"] = True
                                _pend.pop("approval_pending", None)
                            supabase_sync.apply_job_result(state, cid, _pend)
                        except Exception as _c49_exc:
                            print('[c49] best-effort sync/manifest fail: '
                                  + type(_c49_exc).__name__)

                    while _attempt + 1 < _regen_limit:
                        _attempt += 1
                        _attempted_regen = True
                        try:
                            _rel = _ni_m.release_on_failure(
                                state, (_nov_res or {}).get(
                                    "reservation_id"),
                                "novelty_regen_retry",
                                _dt_m.datetime.now(
                                    _dt_m.timezone.utc).isoformat())
                            if not (isinstance(_rel, dict)
                                    and _rel.get("ok") is True):
                                state["novelty_release_failures"] = \
                                    int(state.get(
                                        "novelty_release_failures")
                                        or 0) + 1
                        except Exception:
                            state["novelty_release_failures"] = int(
                                state.get("novelty_release_failures")
                                or 0) + 1
                        _reserved = None
                        while _attempt < _regen_limit:
                            if not _fresh_regen_item(
                                    item, ch, kind, _attempt, state):
                                break
                            _nov_cand = _nov_candidate_for(item, kind, ch)
                            _nov_now = _dt_m.datetime.now(
                                _dt_m.timezone.utc).isoformat()
                            _nov_try = _ni_m.reserve_before_generation(
                                state, item, ch, str(cid), _nov_now,
                                ttl_seconds=21600)
                            if (isinstance(_nov_try, dict)
                                    and _nov_try.get("ok") is True):
                                _nov_res = _nov_try
                                _reserved = _nov_try
                                break
                            _last_why = (_nov_try.get("message")
                                         or _nov_try.get("wajah")
                                         or _nov_try.get("verdict")
                                         or _last_why
                                         if isinstance(_nov_try, dict)
                                         else _last_why)
                            _attempt += 1
                        if not _reserved:
                            break
                        run_item = _prepare_run_item(
                            item, state, kind, cid, prompt_history,
                            hook_history)
                        try:
                            supabase_sync.mark_job_running(state, cid)
                        except Exception as _c49_exc:
                            print('[c49] best-effort sync/manifest fail: '
                                  + type(_c49_exc).__name__)
                        try:
                            result = run_job(
                                run_item, job_dir, env=env,
                                runners=runners, uploader=uploader)
                        except Exception as _rje:
                            result = {
                                "generation_status": "blocked",
                                "generation_error":
                                    f"run_job fail: {_rje}"}
                        if not isinstance(result, dict):
                            result = {
                                "generation_status": "blocked",
                                "generation_error":
                                    "run_job returned non-dict"}
                        st = result.get("generation_status")
                        if st not in ALLOWED:
                            result["generation_error"] = (
                                f"ajnabee generation_status '{st}' blocked")
                            st = "blocked"
                            result["generation_status"] = st
                        _commit_diversity_if_ran(
                            state, run_item, result)
                        if ch == "editing" and st == "done" \
                                and result.get("rendered_effect") is not None:
                            try:
                                import effect_registry as _er
                                _er.record_rendered_effect(
                                    state, result["rendered_effect"],
                                    job_id=str(cid))
                            except Exception:
                                pass  # C49:OPTIONAL-IMPORT
                        try:
                            supabase_sync.apply_job_result(
                                state, cid, result)
                        except Exception as _c49_exc:
                            print('[c49] best-effort sync/manifest fail: '
                                  + type(_c49_exc).__name__)
                        if st != "done":
                            _retry_non_done = True
                            break
                        _mg = _media_audio_novelty_gate(
                            state, result, ch, cid, kind, env=env)
                        if _mg.get("ok"):
                            _retry_ok = True
                            result["media_novelty"] = _mg
                            break
                        _last_why = (_mg.get("wajah") or _last_why)

                    if not (_retry_ok or _retry_non_done):
                        result["retry_count"] = max(_rc0, _attempt)
                        result["novelty_variation"] = max(_nv0, _attempt)
                        _status_up = str((_mg or {}).get("status")
                                         or "").upper()
                        result["generation_status"] = (
                            "queued" if _attempted_regen else
                            "WAITING_FOR_MEDIA_REVIEW"
                            if _status_up in (
                                "WAITING", "WAITING_FOR_MEDIA_REVIEW")
                            else "blocked")
                        if _attempted_regen:
                            result["generation_error"] = (
                                "novelty block ke baad fresh content "
                                "bhi fail: " + str(_last_why))
                        else:
                            result["generation_error"] = str(_last_why)
                        result["media_novelty"] = _mg
                        # Rejected media review ke liye reh sakta hai,
                        # par READY/approval record kabhi nahi.
                        if (result.get("remote_verified") is True
                                and isinstance(result.get("media_url"), str)
                                and result["media_url"].startswith("https://")):
                            # Owner-review asal raasta: Approval mein
                            # preview card dikhega, approve band rahega.
                            result["preview_only"] = True
                            result["media_review_pending"] = True
                            result["ready_blocked_wajah"] = str(_last_why)
                            result.pop("approval_pending", None)
                        try:
                            supabase_sync.apply_job_result(
                                state, cid, result)
                        except Exception:
                            for _cont in ("posts", "generation_jobs"):
                                for _it in state.get(_cont) or []:
                                    if isinstance(_it, dict) and _it.get(
                                            "id") in (cid, item.get(
                                                "post_id")):
                                        _it["generation_status"] = \
                                            result["generation_status"]
                                        _it["preview_only"] = True
                                        _it.pop("approval_pending", None)
                                        if _it.get("status") in (
                                                "READY", "APPROVED"):
                                            _it["status"] = "MAKING"
                        st = result["generation_status"]
                else:
                    result["media_novelty"] = _mg
            if st == "done":
                try:
                    import asset_registry as _reg
                    _sha = _reg.sha_of_file(result.get("file") or "")
                    if not _sha:
                        _ar = {"ok": False, "wajah":
                               "exact file nahi mili — URL/id hash par "
                               "asset register band"}
                    else:
                        _ar = _reg.register(
                            state, _sha, ch, cid,
                            content_type=str(
                                "song_teaser" if (result.get(
                                    "song_outputs") or {}).get("long")
                                else kind or ""),
                            source=str(result.get("source") or
                                       item.get("source") or
                                       "channel-manager-generated"),
                            rights=str(result.get("rights") or
                                       item.get("rights") or
                                       "own-generated"),
                            media_ref=str(result.get("media_url") or ""),
                            thumbnail_sha=str(
                                result.get("thumbnail_sha256") or
                                item.get("thumbnail_sha256") or ""),
                            audio_sha=str(result.get("audio_sha256") or
                                          item.get("audio_sha256") or ""))
                    _outs2 = result.get("song_outputs") or {}
                    if not isinstance(_outs2, dict):
                        _outs2 = {}
                    if _ar["ok"] and (_outs2.get("long") or {}).get(
                            "file"):
                        _lsha = _reg.sha_of_file(
                            _outs2["long"]["file"])
                        if _lsha:
                            _lar = _reg.register(
                                state, _lsha, ch, cid,
                                content_type="song_long",
                                source=str(result.get("source") or
                                           "channel-manager-generated"),
                                rights=str(result.get("rights") or
                                           "own-generated"),
                                media_ref=str(_outs2["long"].get(
                                    "media_url") or ""),
                                audio_sha=str(result.get(
                                    "audio_sha256") or ""))
                        else:
                            _lar = {"ok": False, "wajah":
                                     "long MP4 exact file nahi mili — "
                                     "asset register band"}
                        if _lar["ok"]:
                            _outs2["long"]["asset_id"] = (
                                _lar.get("entry") or {}).get(
                                "asset_id", "")
                            _outs2["teaser"]["asset_id"] = (
                                _ar.get("entry") or {}).get(
                                "asset_id", "")
                        else:
                            _ar = _lar
                    if _ar["ok"] and result.get("song_package") and \
                            result.get("audio_file") and \
                            (_outs2.get("long") or {}).get("file"):
                        # Phase5 linkage: master+long+teaser+visuals
                        # ek package, sha file bytes se verify
                        try:
                            from song_asset_linkage import \
                                register_song_package
                            def _asset(path):
                                return {"path": path,
                                        "sha256": _reg.sha_of_file(path),
                                        "source": "channel-manager-generated",
                                        "rights": "own-generated"}
                            _visuals = [_asset(m["path"]) for m in
                                        result.get("photo_manifest") or []
                                        if isinstance(m, dict)
                                        and m.get("path")
                                        and os.path.isfile(m["path"])]
                            if not _visuals:
                                # Injected backgrounds (batch16):
                                # manifest na ho tabhi ye visual
                                # asset bante hain; dono na hon toh
                                # linkage bina-visual BLOCKED hi dega.
                                _visuals = [
                                    _asset(m["path"]) for m in
                                    result.get("background_assets")
                                    or []
                                    if isinstance(m, dict)
                                    and m.get("path")
                                    and os.path.isfile(m["path"])]
                            _pkg = register_song_package(
                                state,
                                song_master_id=result["song_package"].get(
                                    "song_master_id") or cid,
                                job_id=cid, channel=ch,
                                master_audio=_asset(result["audio_file"]),
                                long_video=_asset(_outs2["long"]["file"]),
                                teaser_video=_asset(result["file"]),
                                visual_assets=_visuals)
                            if not _pkg.get("ok"):
                                _ar = {"ok": False, "wajah":
                                       "song package linkage fail: "
                                       + "; ".join(_pkg.get("problems")
                                                   or [])[:300]}
                            else:
                                result["song_package"]["registered"] = len(
                                    _pkg.get("registered") or [])
                        except Exception as _pkge:
                            _ar = {"ok": False, "wajah":
                                   f"song package linkage crash: {_pkge}"}
                    if _ar["ok"]:
                        _posts_all = state.get("posts") or []
                        if not isinstance(_posts_all, list):
                            _posts_all = []
                        for _p in _posts_all:
                            if isinstance(_p, dict) and _p.get(
                                    "id") in (cid, item.get("post_id")):
                                _p["asset_sha256"] = _sha
                        _so = result.get("song_outputs") or {}
                        if isinstance(_so, dict) and _so.get("long"):
                            for _c in ("posts", "generation_jobs"):
                                _items = state.get(_c) or []
                                if not isinstance(_items, list):
                                    _items = []
                                for _it in _items:
                                    if isinstance(_it, dict) and _it.get(
                                            "id") in (cid, item.get(
                                                "post_id")) and isinstance(
                                                _it.get("song_outputs"),
                                                dict):
                                        for _k in ("long", "teaser"):
                                            if _k in _it["song_outputs"]:
                                                _it["song_outputs"][_k][
                                                    "asset_id"] = _so[
                                                    _k].get("asset_id", "")
                    else:
                        result["generation_status"] = "blocked"
                        result["generation_error"] = _ar["wajah"]
                        _preserve_preview_on_block(result)
                        try:
                            supabase_sync.apply_job_result(
                                state, cid, result)
                        except Exception as _c49_exc:
                            print('[c49] best-effort sync/manifest fail: '
                                  + type(_c49_exc).__name__)
                except Exception as _re_e:
                    result["generation_status"] = "blocked"
                    result["generation_error"] = (
                        f"asset registry fail: {_re_e}")
                    _preserve_preview_on_block(result)
                    try:
                        supabase_sync.apply_job_result(state, cid, result)
                    except Exception as _c49_exc:
                        print('[c49] best-effort sync/manifest fail: '
                              + type(_c49_exc).__name__)
                try:
                    import p0_amal
                    if kind in ("song", "song_reel") and not result.get(
                            "song_outputs"):
                        result["song_outputs"] = p0_amal.song_outputs()
                except Exception:
                    pass  # C49:OPTIONAL-IMPORT
                # Phase-3 commit: record fail swallow NAHI — visible
                # blocked, wajah generation_error mein
                if result.get("generation_status") == "done":
                    try:
                        import novelty_integration as _ni2
                        import asset_registry as _reg2
                        _csha = _reg2.sha_of_file(
                            result.get("file") or "")
                        _commit = _ni2.commit_after_generation(
                            state, _nov_res.get("reservation_id"),
                            _nov_res.get("lease_version"), _csha,
                            datetime.datetime.now(
                                datetime.timezone.utc).isoformat(),
                            ch, str(cid), _nov_res.get("candidate"),
                            candidate_kwargs=_nov_cand,
                            post_id=str(item.get("post_id") or cid))
                        if not (isinstance(_commit, dict)
                                and _commit.get("ok") is True):
                            # Commit idempotent hai (same sha =
                            # duplicate ok, record duplicate ok) —
                            # ek transient fail par asal photo/
                            # gaana blocked na ho, ek baar aur.
                            _commit = _ni2.commit_after_generation(
                                state, _nov_res.get("reservation_id"),
                                _nov_res.get("lease_version"), _csha,
                                datetime.datetime.now(
                                    datetime.timezone.utc).isoformat(),
                                ch, str(cid), _nov_res.get("candidate"),
                                candidate_kwargs=_nov_cand,
                                post_id=str(item.get("post_id") or cid))
                        if not (isinstance(_commit, dict)
                                and _commit.get("ok") is True):
                            result["generation_status"] = "blocked"
                            result["generation_error"] = (
                                "novelty commit fail: "
                                + str((_commit or {}).get("reason")
                                      or _commit))
                            _preserve_preview_on_block(result)
                            supabase_sync.apply_job_result(
                                state, cid, result)
                    except Exception as _ce:
                        result["generation_status"] = "blocked"
                        result["generation_error"] = (
                            f"novelty commit error: {_ce}")
                        _preserve_preview_on_block(result)
                        try:
                            supabase_sync.apply_job_result(
                                state, cid, result)
                        except Exception as _c49_exc:
                            print('[c49] best-effort sync/manifest fail: '
                                  + type(_c49_exc).__name__)

            # fail/blocked par reservation release (waiting par rakho —
            # retry idempotent, duplicate band rahe; done par commit
            # upar ho chuka, GENERATED release nahi hoga)
            if result.get("generation_status") not in (
                    "done", "waiting", "queued", "running", "rendered",
                    "WAITING_FOR_FREE_GPU", "WAITING_FOR_FREE_QUOTA",
                    "waiting_for_free_gpu", "waiting_for_free_quota",
                    "WAITING_FOR_LYRICS", "WAITING_FOR_VOCAL_REVIEW",
                    "WAITING_FOR_LYRIC_ALIGNMENT",
                    "WAITING_FOR_MEDIA_REVIEW"):
                try:
                    import novelty_integration as _ni3
                    _rel3 = _ni3.release_on_failure(
                        state, _nov_res.get("reservation_id"),
                        str(result.get("generation_status") or "failed"),
                        datetime.datetime.now(
                            datetime.timezone.utc).isoformat())
                    if not (isinstance(_rel3, dict)
                            and _rel3.get("ok") is True):
                        state["novelty_release_failures"] = int(
                            state.get("novelty_release_failures")
                            or 0) + 1
                except Exception:
                    state["novelty_release_failures"] = int(
                        state.get("novelty_release_failures") or 0) + 1

            if on_status:
                try:
                    on_status(state)
                    _on_status_error = ""
                except Exception as _ose:
                    # done status barkarar; error summary mein dikhega,
                    # state dict mein kabhi nahi (upsert hota hai)
                    _on_status_error = _redact(
                        f"{type(_ose).__name__}: {_ose}")[:200]

            st_final = result.get("generation_status")
            if st_final not in ALLOWED:
                st_final = "blocked"
            _life = "blocked" if st_final == "blocked" else st_final
            try:
                _posts_final = state.get("posts") or []
                if not isinstance(_posts_final, list):
                    _posts_final = []
                _pfin = next((p for p in _posts_final
                              if isinstance(p, dict) and p.get("id") in (
                                  cid, item.get("post_id"))), None)
                if _pfin is not None:
                    _life = supabase_sync.lifecycle_of(st_final, _pfin)
            except Exception:
                pass  # C49:BEST-EFFORT-SYNC
            summary.append(_row(
                cid, container, result.get("kind") or kind, st_final,
                error=result.get("generation_error"),
                channel=ch,
                media_url=result.get("media_url"),
                thumb_url=result.get("thumbnail_url"),
                artifact=result.get("artifact"),
                route=result.get("route"),
                media_note=result.get("media_note"),
                song_outputs=_song_summary(result.get("song_outputs")),
                note=result.get("generation_note"),
                lifecycle=_life,
                probe=result.get("probe"),
                quality=result.get("quality"),
                qa=result.get("qa"),
                vocal_verified=result.get("vocal_verified"),
                lyric_alignment_verified=result.get(
                    "lyric_alignment_verified"),
                snap_plan=result.get("snap_plan"),
                variety=result.get("variety"),
                on_status_error=_on_status_error,
                song_wait_status=result.get("song_wait_status") or "",
                vocal_qa=_compact_vocal_qa(
                    result.get("vocal_report"), result.get("alignment")),
                upload_status=result.get("upload_status"),
                package_ready=_package_ready(result, item),
                remote_verified=result.get("remote_verified"),
                approval_pending=result.get("approval_pending"),
                preview_only=result.get("preview_only"),
                ready_blocked_wajah=result.get(
                    "ready_blocked_wajah") or "",
                photo_proof=_photo_proof_summary(
                    result.get("photo_manifest")
                    or result.get("editing_photo_proof")
                    or result.get("photo_proof")),
                visual_reviews=result.get("visual_reviews"),
                preview_upload_error=result.get(
                    "preview_upload_error") or "",
                attempts=result.get("attempts")
                or result.get("photo_attempts"),
                provider_calls=result.get("provider_calls"),
                retry_count=item.get("retry_count"),
                thumbnail_sha256=result.get("thumbnail_sha256") or "",
                thumbnail_path=result.get("thumbnail_path") or "",
                thumbnail_error=result.get("thumbnail_error") or "",
                audio_url=result.get("audio_url") or ""))
        except Exception as _outer_e:
            summary.append(_row("", "", None, "blocked",
                                f"queue orchestrator entry fail: {_outer_e}"))
    return summary


# ---------------- auto-post plan (taalon ke peeche) ----------------

# ---------------- posting P0: ledger + result save ----------------

def _ledger(state):
    if not isinstance(state, dict):
        return []
    led = state.get("postingLedger")
    if not isinstance(led, list):
        led = []
        state["postingLedger"] = led
    return led


def _ledger_entry(state, post_id, platform):
    if not isinstance(state, dict):
        return None
    for e in _ledger(state):
        if isinstance(e, dict) and e.get("post_id") == post_id \
                and e.get("platform") == platform:
            return e
    return None


def _download_media(url, dest_dir=None):
    """https media_url se local MP4 (YouTube ko bytes chahiye).
    Size jaanch ke saath; fail par saaf error, aadhi file nahi."""
    import os
    import tempfile
    import urllib.request
    import urllib.parse
    import ipaddress
    import re

    if dest_dir is not None:
        if not isinstance(dest_dir, str):
            raise ValueError("dest_dir string hona chahiye")
        if not os.path.isdir(dest_dir):
            raise ValueError("dest_dir valid directory nahi hai")

    def _looks_numeric_host(host):
        """True agar har dot-label decimal ya 0x-hex ho (resolver IP samajh sakta hai)."""
        labels = host.split('.')
        for label in labels:
            if not label:
                return False
            if label.isdigit():
                continue
            if re.fullmatch(r'0[xX][0-9a-fA-F]+', label):
                continue
            return False
        return True

    def _validate_url(raw):
        if not isinstance(raw, str):
            raise ValueError("URL type galat hai")
        s = raw.strip()
        if not s:
            raise ValueError("URL khali hai")
        if re.search(r'[\s\x00-\x1f\x7f]', s):
            raise ValueError("URL mein invalid characters hain")
        try:
            parsed = urllib.parse.urlparse(s)
        except Exception:
            raise ValueError("URL parse nahi hua")
        if parsed.scheme.lower() != "https":
            raise ValueError("Sirf https URLs allowed hain")
        if parsed.hostname is None:
            raise ValueError("Hostname missing hai")
        try:
            _ = parsed.port
        except ValueError:
            raise ValueError("Invalid port")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("Credentials allowed nahi hain")
        host = parsed.hostname.rstrip(".").lower()

        if host == "localhost" or host.endswith(".localhost"):
            raise ValueError("Hostname blocked hai")

        # IP literal / numeric-form checks (parse aur decide alag)
        ip = None
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            ip = None

        if ip is not None:
            if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
                ip = ip.ipv4_mapped
            if (ip.is_private or ip.is_loopback or ip.is_link_local or
                    ip.is_multicast or ip.is_reserved or ip.is_unspecified):
                raise ValueError("Hostname blocked hai")
            # public canonical IP -> allowed
        else:
            if _looks_numeric_host(host):
                raise ValueError("Hostname blocked hai")
            # DNS name -> allowed

        return urllib.parse.urlunparse((
            parsed.scheme, parsed.netloc, parsed.path or "/",
            parsed.params, parsed.query, ""
        ))

    try:
        clean_url = _validate_url(url)
    except ValueError:
        raise ValueError("media_url invalid hai")

    class CustomRedirectHandler(urllib.request.HTTPRedirectHandler):
        max_redirections = 5
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            new_clean = _validate_url(newurl)
            return super().redirect_request(req, fp, code, msg, headers, new_clean)

    MAX_SIZE = 300 * 1024 * 1024
    MIN_SIZE = 10_000

    fd, path = tempfile.mkstemp(suffix=".mp4", dir=dest_dir)
    os.close(fd)
    try:
        req = urllib.request.Request(
            clean_url, headers={"User-Agent": "channel-manager/1.0"}
        )
        opener = urllib.request.build_opener(CustomRedirectHandler)
        with opener.open(req, timeout=300) as r:
            ct = r.headers.get("Content-Type", "").lower()
            bad_ct = (
                ct.startswith("text/html") or ct.startswith("text/plain") or
                ct.startswith("application/json") or
                ct.startswith("application/xml") or ct.startswith("text/xml")
            )
            if bad_ct:
                raise ValueError("Content-type video nahi hai")

            cl = r.headers.get("Content-Length")
            if cl is not None:
                cl_int = None
                try:
                    cl_int = int(cl)
                except ValueError:
                    cl_int = None
                if cl_int is not None and cl_int > MAX_SIZE:
                    raise ValueError("File size limit exceed hui")

            total = 0
            with open(path, "wb") as f:
                while True:
                    chunk = r.read(1024 * 1024)
                    if chunk is None:
                        raise ValueError("Download stream error aaya")
                    if not isinstance(chunk, bytes):
                        raise ValueError("Download stream galat data")
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_SIZE:
                        raise ValueError("File size limit exceed hui")
                    f.write(chunk)

        if total <= MIN_SIZE:
            raise ValueError("download hui file bahut chhoti hai")
        with open(path, "rb") as f:
            header = f.read(8)
        if len(header) < 8 or header[4:8] != b"ftyp":
            raise ValueError("File valid MP4 nahi hai")

        return path
    except Exception as e:
        try:
            os.unlink(path)
        except OSError:
            pass  # C49:CLEANUP
        if hasattr(e, "code"):
            raise ValueError(f"Download fail hua (HTTP {e.code})")
        raise ValueError("Download fail hua")


_ALLOWED_PLATFORMS = ("youtube", "instagram")
_YOUTUBE_URL_HOSTS = ("youtube.com", "www.youtube.com",
                      "youtu.be", "m.youtube.com")
_INSTAGRAM_URL_HOSTS = ("instagram.com", "www.instagram.com")
_YOUTUBE_VIDEO_ID_RE = r"^[A-Za-z0-9_-]{11}$"
_INSTAGRAM_MEDIA_ID_RE = r"^[A-Za-z0-9_-]{5,64}$"


def _is_valid_https_url(url, allowed_hosts):
    """https + allowed host hi; userinfo/port wala URL bhi nahi."""
    if not isinstance(url, str):
        return False
    url = url.strip()
    if not url.startswith("https://"):
        return False
    try:
        parsed = urllib.parse.urlparse(url)
        _ = parsed.port
    except Exception:
        return False
    if parsed.scheme != "https" or parsed.username or parsed.password:
        return False
    host = (parsed.hostname or "").rstrip(".").lower()
    return host in allowed_hosts and parsed.port is None


def _extract_youtube_video_id(url):
    if not _is_valid_https_url(url, _YOUTUBE_URL_HOSTS):
        return None
    parsed = urllib.parse.urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if host == "youtu.be":
        vid = parsed.path.lstrip("/").split("/", 1)[0]
        return vid if re.match(_YOUTUBE_VIDEO_ID_RE, vid) else None
    vids = urllib.parse.parse_qs(parsed.query).get("v")
    if vids and isinstance(vids[0], str) \
            and re.match(_YOUTUBE_VIDEO_ID_RE, vids[0]):
        return vids[0]
    parts = [x for x in parsed.path.split("/") if x]
    if len(parts) >= 2 and parts[0] in ("shorts", "embed") \
            and re.match(_YOUTUBE_VIDEO_ID_RE, parts[1]):
        return parts[1]
    return None


def _save_publish_result(state, post, platform, result):
    """Asal publish safal ho toh POSTED/posted_url/posted_at post
    mein + ledger mein. Dry-run/error par kuch nahi badalta.
    Hardened (batch22): sirf youtube/instagram, https+allowed-host
    URL ya asal pattern media_id; nakli par post/state bilkul
    mutate nahi, False. Asal shapes: posting.py YT
    {dry_run:False, video_id, url:https://youtu.be/<11>}, IG
    {dry_run:False, media_id:<str>}."""
    if not isinstance(result, dict) or not isinstance(post, dict) \
            or not isinstance(state, dict):
        return False
    if result.get("dry_run") is not False \
            and result.get("dry_run") is not None:
        return False
    if result.get("error") or result.get("status") in (
            "error", "blocked", "failed"):
        return False
    if platform not in _ALLOWED_PLATFORMS:
        return False
    url = result.get("url") or ""
    media_id = result.get("video_id") or result.get("media_id") or ""
    if not isinstance(url, str) or not isinstance(media_id, str):
        return False
    url, media_id = url.strip(), media_id.strip()
    if platform == "youtube":
        if url:
            if not _is_valid_https_url(url, _YOUTUBE_URL_HOSTS):
                return False
            vid = _extract_youtube_video_id(url)
            if vid is None or (media_id and media_id != vid):
                return False
            media_id = vid
        elif re.match(_YOUTUBE_VIDEO_ID_RE, media_id):
            url = f"https://www.youtube.com/watch?v={media_id}"
        else:
            return False
    else:  # instagram
        if not re.match(_INSTAGRAM_MEDIA_ID_RE, media_id):
            return False
        if url:
            if not _is_valid_https_url(url, _INSTAGRAM_URL_HOSTS):
                return False
        else:
            url = f"https://www.instagram.com/reel/{media_id}/"
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    urls = post.get("posted_urls")
    if not isinstance(urls, dict):
        urls = {}
        post["posted_urls"] = urls
    urls[platform] = url
    post["status"] = "POSTED"
    post["posted_url"] = post.get("posted_url") or url
    post["posted_at"] = post.get("posted_at") or now
    post["posted_platform"] = platform
    led = _ledger_entry(state, post.get("id"), platform)
    if led is None:
        led = {"post_id": post.get("id"), "platform": platform}
        _ledger(state).append(led)
    led.update(status="posted", posted_url=url, media_id=str(media_id),
               posted_at=now)
    return True


def _already_posted(state, post, platform):
    if not isinstance(state, dict) or not isinstance(post, dict):
        return None
    # Cycle67 apply (16 Dec): saari matching entries scan karo, sirf
    # pehli nahi — purani duplicate entries mein stale attempting/
    # posted pehli failed ke peeche chhup sakta tha aur duplicate
    # post ka darwaza khulta tha. Posted sabse mazboot, phir
    # attempting (crash/persist_blocked duplicate-rok barkarar).
    _attempting_led = None
    for led in _ledger(state):
        if not isinstance(led, dict) \
                or led.get("post_id") != post.get("id") \
                or led.get("platform") != platform:
            continue
        if led.get("status") == "posted":
            return led
        if led.get("status") == "attempting" and _attempting_led is None:
            _attempting_led = led
    if _attempting_led is not None:
        return _attempting_led
    urls = post.get("posted_urls") or {}
    if isinstance(urls, dict) and isinstance(urls.get(platform), str) \
            and urls[platform].strip():
        return {"status": "posted", "posted_url": urls[platform]}
    return None


def _call_poster(fn, *a, state=None, **k):
    """Poster ko state (final OK) tabhi do jab woh leta ho —
    purane stub bina state ke bhi chalenge, asal posting.py
    state lekar app toggle ka final OK maanta hai."""
    import inspect
    try:
        params = inspect.signature(fn).parameters
        has_var_kw = any(v.kind == inspect.Parameter.VAR_KEYWORD
                         for v in params.values())
        if "state" in params or has_var_kw:
            k["state"] = state
        # thumbnail_path naya optional kwarg hai — purana stub jo use
        # nahi leta, use zabardasti mat do (asal posting.py leta hai)
        if "thumbnail_path" in k and not has_var_kw \
                and "thumbnail_path" not in params:
            del k["thumbnail_path"]
        # C31: poster ke andar approval jaanch ke liye item; purana
        # stub jo item nahi leta use zabardasti mat do.
        if "item" in k and not has_var_kw and "item" not in params:
            del k["item"]
    except (TypeError, ValueError):
        k["state"] = state
    res = fn(*a, **k)
    # Cycle74 apply (16 Dec): publish_blocked/recheck_blocked/
    # pre_poster_blocked internal poster-zero counting marker hain,
    # poster result nahi. Poster khud woh marker lautaye toh
    # counting all-marker branch overall "blocked" bol deti thi —
    # success+marker par post POSTED/ledger posted hote hue bhi
    # blocked, blocked+marker par poster chalte hue bhi
    # poster-zero ka jhooth. Poster return se sirf ye teen marker
    # copy par hatao; baaki key (url/media_id/error/status,
    # already-*/persist_blocked Cycle73 ke liye) waisi hi.
    # Genuine internal marker pipeline khud lagati hai, poster
    # call se nahi aata, isliye woh barkarar. _call_poster hi
    # ekmatra poster-call raasta hai (5 site), isliye yahi jagah.
    if isinstance(res, dict) and any(
            m in res for m in ("publish_blocked", "recheck_blocked",
                               "pre_poster_blocked")):
        res = {kk: vv for kk, vv in res.items() if kk not in (
            "publish_blocked", "recheck_blocked",
            "pre_poster_blocked")}
    return res

def _yt_tags_from_caption(caption):
    """Caption ke #hashtag -> YouTube tags bina '#' ke (tags mein #
    galat hai, woh description/caption ki cheez hai). Dedupe
    case-insensitive, khaali '#' akela skip, kram barkarar."""
    if not isinstance(caption, str):
        return []
    out, seen = [], set()
    for tok in caption.split():
        if not tok.startswith("#"):
            continue
        tag = _strip_control(tok.lstrip("#").strip(".,!?;:\"'()[]{}"))
        if not tag or tag.lower() in seen:
            continue
        seen.add(tag.lower())
        out.append(tag)
    return out


def _resolve_yt_privacy(post, gate_allowed, publish_allowed):
    """YouTube privacy hardcode nahi — gate/approval se aati hai:
    - posting gate band (17 Dec 2026 se pehle ya final OK nahi)
      ya per-destination publish_decision pass nahi -> 'private',
      public kabhi nahi (dry-run payload mein bhi nahi).
    - dono khule + post APPROVED -> post ki desired privacy
      (youtube_privacy/privacy/visibility field), na ho toh 'public'
      (approval ka matlab hi public karna hai).
    - desired value galat/garbage -> fail-closed 'private'."""
    if gate_allowed is not True or publish_allowed is not True:
        return "private"
    if not isinstance(post, dict) or post.get("status") != "APPROVED":
        return "private"
    desired = None
    for field in ("youtube_privacy", "privacy", "visibility"):
        v = post.get(field)
        if isinstance(v, str) and v.strip():
            desired = v.strip().lower()
            break
        if v is not None and not isinstance(v, str):
            return "private"
    if desired is None:
        return "public"
    return desired if desired in ("public", "private", "unlisted") \
        else "private"


def posting_plans(state, local_files=None, today=None, poster=None, persist=None):
    """APPROVED post (schedule aaj ya pehle) ke liye posting.py chalao.
    Taala band = dry-run payload, network nahi (posting.py ka niyam).
    Taala khula + media bytes runner par nahi = blocked, post nahi.
    local_files: {post_id: path} is run mein bani file ke liye."""
    def _redact(s, limit=200):
        """Secrets redact karo: token/access_token/api_key/Bearer, long
        hex/base64-ish strings, URL query strings. 200 chars tak."""
        if not isinstance(s, str):
            try:
                s = str(s)
            except Exception:
                s = "?"
        import re as _re
        s = _re.sub(r'(?i)(token|access_token|api_key|apikey|secret|password|bearer)\s*[=:]\s*[^\s,;&"\']+', r'\1=***', s)
        s = _re.sub(r'(?i)(authorization|proxy-authorization)\s*:\s*[^\s,;&"\']+', r'\1: ***', s)
        s = _re.sub(r'(?i)\b(?:[0-9a-f]{16,}|[A-Za-z0-9_\-]{20,})\b', '***', s)
        s = _re.sub(r'(\?[^#\s]*)', '?***', s)
        return s[:limit]

    import posting
    import channel_manifest as _cm0
    if not isinstance(state, dict):
        return []
    _posts = state.get("posts")
    if not isinstance(_posts, list):
        return []
    if local_files is None or not isinstance(local_files, dict):
        local_files = {}
    if poster is None or not isinstance(poster, dict):
        poster = {}
    _now = today
    today = _cm0.ist_today(today)
    _seen_ids = set()
    plans = []
    for post in _posts:
        if not isinstance(post, dict) or post.get("status") != "APPROVED":
            continue
        _pid = post.get("id")
        # Cycle75 apply (16 Dec): id list/dict (malformed state) ho
        # toh _pid in _seen_ids TypeError unhashable se poora
        # posting_plans crash ho jata tha — baaki saare valid
        # APPROVED post bhi us run mein bina plan reh jate the.
        # Asal id string hai (local_files key str), isliye non-str/
        # khaali id fail-closed blocked + continue; valid id strip
        # NAHI (ledger/local_files matching asal value se hai),
        # sirf khaali-jaancha strip se.
        if not isinstance(_pid, str) or not _pid.strip():
            plans.append({"id": _pid, "channel": post.get("channel"),
                          "status": "blocked",
                          "error": "post id galat/khaali — post band"})
            continue
        if _pid in _seen_ids:
            plans.append({"id": _pid, "channel": post.get("channel"),
                          "status": "blocked",
                          "error": "duplicate post id is run mein"})
            continue
        _seen_ids.add(_pid)
        channel = post.get("channel")
        sched = str(post.get("scheduleDate") or "").strip()
        if not sched:
            plans.append({"id": _pid, "channel": channel,
                          "status": "blocked",
                          "error": "scheduleDate khaali — tareekh "
                                   "bina post band"})
            continue
        import datetime as _dtv
        try:
            _sched_d = _dtv.date.fromisoformat(sched[:10])
            if len(sched) > 10 and sched[10] not in "T ":
                raise ValueError
        except ValueError:
            plans.append({"id": _pid, "channel": channel,
                          "status": "blocked",
                          "error": f"scheduleDate galat: {sched} — post band"})
            continue
        if _sched_d > today:
            continue
        # Cycle76 apply (16 Dec): channel list/dict (malformed
        # state) ho toh CHANNEL_NAMES dict-membership TypeError
        # unhashable se poora posting_plans crash ho jata tha —
        # baaki valid APPROVED post bhi bina plan reh jate the.
        # Non-str channel fail-closed blocked + continue; unknown
        # string channel ka purana silent skip barkarar. Future
        # post pehle hi skip, isliye visibility semantics waisi hi.
        if not isinstance(channel, str):
            plans.append({"id": _pid, "channel": channel,
                          "status": "blocked",
                          "error": "channel galat — post band"})
            continue
        if channel not in supabase_sync.CHANNEL_NAMES:
            continue
        import channel_manifest as _cm3
        _dest = _cm3.destinations(post)
        if not _dest["ok"]:
            plans.append({"id": _pid, "channel": channel,
                          "status": "blocked", "error": _dest["wajah"]})
            continue
        plats = _dest["destinations"]
        _due = _cm3.schedule_due(post, now=_now)
        if not _due["due"]:
            plans.append({"id": _pid, "channel": channel,
                          "status": "blocked" if _due["blocked"] else "scheduled",
                          "error": _due["wajah"]})
            continue
        _fp = str(post.get("approval_fingerprint") or "")
        if not _fp.startswith("sha256-"):
            plans.append({"id": _pid, "channel": channel,
                          "status": "blocked",
                          "error": "SHA-256 approval fingerprint nahi "
                                   "(missing/FNV band) — dobara "
                                   "approval chahiye"})
            continue
        # Cycle78 apply (16 Dec): generation_kind list/dict
        # (malformed state, jaise ["photo_post"]) ho toh _is_photo
        # str(...) se False ho jata tha — photo_post YouTube par bhi
        # post ho jata tha, jabki photo sirf Instagram ke liye hai.
        # generation_kind/kind dono maujood hon aur alag hon toh bhi
        # pehchan pakki nahi. Dono mein se jo maujood hai woh str
        # ho aur normalized barabar ho, warna fail-closed blocked;
        # absent/khaali aur sirf-ek-str barkarar. Media download/
        # poster se pehle hai, side-effect nahi. Residual: str
        # photo_post->reel badlav fingerprint mein kind na hone se
        # nahi pakda jata — teeno fingerprint formula wala jad-fix
        # alag cycle mein baaki (doc Cycle78).
        _kinds = [post.get("generation_kind"), post.get("kind")]
        _kinds = [_k for _k in _kinds if _k is not None and _k != ""]
        if any(not isinstance(_k, str) for _k in _kinds) or len(
                {_k.strip().lower() for _k in _kinds
                 if _k.strip()}) > 1:
            plans.append({"id": _pid, "channel": channel,
                          "status": "blocked",
                          "error": "generation_kind/kind galat ya "
                                   "alag-alag — post band"})
            continue
        # Cycle77 apply (16 Dec): postingLedger list na ho (corrupt
        # state) toh _ledger use chup-chaap [] se badal deta tha aur
        # publish_ledger_view khaali — duplicate rok gayab, pehle
        # post hua content dobara post ho sakta tha. Ledger maujood
        # par galat (non-list/None, ya list mein non-dict entry)
        # = fail-closed blocked; ledger absent (nayi state) barkarar.
        # Future/not-due post yahan tak aata hi nahi, isliye unki
        # visibility semantics nahi badalti; media download/poster
        # se pehle hai, isliye koi side-effect nahi.
        if "postingLedger" in state and (
                not isinstance(state["postingLedger"], list)
                or any(not isinstance(_e, dict)
                       for _e in state["postingLedger"])):
            plans.append({"id": _pid, "channel": channel,
                          "status": "blocked",
                          "error": "postingLedger galat — duplicate "
                                   "rok ke liye post band"})
            continue
        allowed, why = posting.posting_gate(today=today, state=state)
        path = local_files.get(_pid)
        media_url = str(post.get("media_url") or "")
        _dl_tmp = None
        if allowed:
            _bytes = None
            try:
                if path and os.path.isfile(path):
                    _bytes = open(path, "rb").read()
                elif media_url.startswith("https://"):
                    _dl = poster.get("download") or _download_media
                    if not callable(_dl):
                        raise TypeError("download poster callable nahi")
                    _dl_tmp = _dl(media_url)
                    _bytes = open(_dl_tmp, "rb").read()
            except Exception as e:
                _bytes = None
                plans.append({"id": _pid, "channel": channel,
                              "status": "blocked",
                              "error": "media bytes padhe nahi gaye "
                                       "(" + _redact(e) + ") — post band"})
                continue
            _av = _cm3.approval_valid(post, _bytes)
            if not _av["ok"]:
                if _dl_tmp:
                    try:
                        os.unlink(_dl_tmp)
                    except OSError:
                        pass  # C49:CLEANUP
                plans.append({"id": _pid, "channel": channel,
                              "status": "blocked",
                              "error": _av["wajah"]})
                continue
            if _dl_tmp and not path:
                path = _dl_tmp
        entry = {"id": _pid, "channel": channel,
                 "title": str(post.get("title") or ""),
                 "posting_allowed": allowed, "gate_note": why}
        # Cycle59 apply (16 Dec): photo_post pehchan — kind field pakka
        # nahi, generation_kind pehle. Photo sirf IG jayega, YT nahi.
        _is_photo = str(post.get("generation_kind")
                        or post.get("kind") or "").strip().lower() \
            == "photo_post"
        # Cycle60 apply (16 Dec): photo ke liye youtube by-design
        # not-applicable hai — publish_decision/attempting-ledger/
        # failure-count se bahar, warna IG success par bhi status
        # hamesha "partial" + youtube ledger failed banta tha.
        # entry["youtube"] blocked wajah dry-run/posted dono mein
        # dikhegi (neeche YT branch se). Reel/song untouched.
        _effective_plats = [p for p in plats
                            if not (_is_photo and p == "youtube")]
        if allowed and not path and not media_url.startswith("https://"):
            entry.update(status="blocked",
                         error="taale khule hain par media file/URL "
                               "runner ke paas nahi — post nahi hua")
            plans.append(entry)
            continue
        if allowed:
            for _plat in _effective_plats:
                _prev = _already_posted(state, post, _plat)
                if _prev:
                    entry[_plat] = {
                        "status": "already-" + str(_prev.get("status")),
                        "posted_url": _prev.get("posted_url") or "",
                        "note": "duplicate rok — ledger mein pehle se hai"}
        if allowed:
            # Phase 7 gate: har platform poster se pehle
            # publish_decision (per-destination approval, dono taale,
            # duplicate ledger). Gate band = poster zero.
            import approval_core as _ac
            if isinstance(_now, datetime.datetime):
                _now_dt = _now
            elif isinstance(_now, datetime.date):
                _now_dt = datetime.datetime.combine(
                    _now, datetime.time(23, 59), tzinfo=_ac.IST)
            else:
                _now_dt = datetime.datetime.now(_ac.IST)
            for _plat in _effective_plats:
                if _plat in entry:
                    continue
                try:
                    _dec = _ac.publish_decision(
                        post, {"channel": channel, "platform": _plat},
                        state, os.environ, now=_now_dt)
                except Exception:
                    _dec = {"allowed": False,
                            "wajah": "publish_decision fail-closed"}
                if not _dec.get("allowed"):
                    entry[_plat] = {
                        "status": "blocked", "publish_blocked": True,
                        "error": "publish_decision: "
                                 + str(_dec.get("wajah"))}
            _attempting = []
            for _plat in _effective_plats:
                if _plat not in entry:
                    # Cycle67 apply (16 Dec): purani failed/blocked
                    # entry reuse karo, nayi append mat karo. Nayi
                    # attempting entry final loop/_save (pehli entry
                    # dekhte hain) se kabhi resolve nahi hoti thi —
                    # stale attempting publish_ledger_view rank se
                    # genuine fail ke baad retry hamesha ke liye
                    # "duplicate attempting" par atka deta tha.
                    # Yahan tak pahuncha platform posted/attempting
                    # nahi hai (_already_posted entry bana chuka
                    # hota), isliye reuse surakshit hai.
                    _led = _ledger_entry(state, _pid, _plat)
                    if _led is None:
                        _led = {"post_id": _pid, "platform": _plat}
                        _ledger(state).append(_led)
                    _led.update(
                        status="attempting",
                        attempted_at=datetime.datetime.now(
                            datetime.timezone.utc).isoformat())
                    _led.pop("error", None)
                    _attempting.append(_plat)
            _attempting_persisted = False
            if _attempting and callable(persist):
                try:
                    persist(state)
                    _attempting_persisted = True
                except Exception as _pe:
                    # Attempting persist nahi hua toh poster zero —
                    # warna crash par duplicate post ka darwaza khulta.
                    # Cycle69 apply (16 Dec): ledger "attempting"
                    # in-memory chhodna galat tha — final persist ya
                    # caller (nightly_run) ka final upsert safal hote
                    # hi attempting save ho jata tha aur agli har run
                    # already-attempting par hamesha atki rehti thi,
                    # jabki poster kabhi chala hi nahi. Poster zero
                    # hai isliye "failed" revert surakshit hai
                    # (duplicate risk nahi; persist aadha likh kar
                    # fail hua ho toh baad wala upsert failed se
                    # overwrite karega). Attempting-persist safal +
                    # poster chala ho toh duplicate-rok barkarar.
                    for _plat in _attempting:
                        _led = _ledger_entry(state, _pid, _plat)
                        if _led and _led.get("status") == "attempting":
                            _led["status"] = "failed"
                            _led["error"] = "attempting persist fail"
                        entry[_plat] = {
                            "status": "blocked", "persist_blocked": True,
                            "error": "attempting persist fail ("
                                     + _redact(_pe)
                                     + ") — poster nahi chala"}

        # Cycle73 apply (16 Dec): already-*/persist_blocked internal
        # duplicate-rok marker hain, poster result nahi. Poster khud
        # woh marker lautaye toh final loop continue karke nakli
        # already-posted ko success/POSTED gin leta tha, ledger
        # attempting atka; already-attempting/persist_blocked par
        # retry hamesha band. Poster se pehle bani internal entry
        # wale platform yaad rakho — final loop sirf unhi ko
        # continue karega, poster ka marker blocked+failed hoga.
        _pre_internal_plats = {
            _p for _p in _effective_plats
            if isinstance(entry.get(_p), dict)
            and (entry[_p].get("persist_blocked")
                 or str(entry[_p].get("status", ""))
                 .startswith("already-"))}

        def _recheck(_plat):
            if not allowed:
                return True
            try:
                _b = open(path, "rb").read() if path and \
                    os.path.isfile(path) else None
            except OSError:
                _b = None
            _r = _cm3.approval_valid(post, _b)
            if not _r["ok"]:
                # Cycle65 apply (16 Dec): recheck_blocked marker —
                # poster zero chala, sirf gate roka; bina marker
                # overall "attempted" jhooth banta tha.
                entry[_plat] = {"status": "blocked",
                                "recheck_blocked": True,
                                "error": "per-delivery approval "
                                         "fail: " + _r["wajah"]}
                return False
            return True

        def _is_success(res):
            if not isinstance(res, dict):
                return False
            if res.get("error") or res.get("dry_run"):
                return False
            if res.get("status") in ("posted", "already-posted"):
                return True
            return bool(res.get("url") or res.get("video_id") or res.get("media_id"))

        yt_path, yt_tmp = path, _dl_tmp
        if allowed and not _is_photo and "youtube" in plats \
                and "youtube" not in entry \
                and not path and media_url.startswith("https://"):
            try:
                dl = poster.get("download") or _download_media
                if not callable(dl):
                    raise TypeError("download poster callable nahi")
                yt_tmp = dl(media_url)
                yt_path = yt_tmp
                entry["youtube_download"] = {
                    "bytes": os.path.getsize(yt_path)}
            except Exception as e:
                entry["youtube"] = {"status": "blocked",
                                    "pre_poster_blocked": True,
                                    "error": "media download fail: "
                                             + _redact(e)}
        if "youtube" in entry or "youtube" not in plats:
            pass
        elif _is_photo:
            entry["youtube"] = {"status": "blocked",
                                "error": "photo_post YouTube par nahi "
                                         "jata — sirf Instagram photo"}
        elif not _recheck("youtube"):
            pass
        else:
            yt = poster.get("yt") or posting.yt_upload
            if not callable(yt):
                entry["youtube"] = {"status": "blocked",
                                    "pre_poster_blocked": True,
                                    "error": "yt poster callable nahi"}
            else:
                try:
                    _cap = post.get("caption") or ""
                    if not isinstance(_cap, str):
                        _cap = str(_cap)
                    # Privacy gate/approval se: gate band = private
                    # (public kabhi nahi); gate khula aur yahan tak
                    # pahunche matlab publish_decision bhi pass
                    # (fail hota toh entry["youtube"] pehle se blocked
                    # hota aur ye branch chalti hi nahi).
                    _yt_privacy = _resolve_yt_privacy(
                        post, gate_allowed=allowed,
                        publish_allowed=allowed and "youtube" not in entry)
                    entry["youtube_privacy"] = _yt_privacy
                    _thumb = local_files.get(str(_pid) + ":thumbnail") \
                        or post.get("thumbnail_path")
                    if not (isinstance(_thumb, str) and _thumb
                            and os.path.isfile(_thumb)):
                        _thumb = None
                        _turl = post.get("thumbnail_url")
                        if isinstance(_turl, str) and \
                                _turl.startswith("https://"):
                            try:
                                _dl2 = poster.get("download") \
                                    or _download_media
                                _thumb = _dl2(_turl)
                            except Exception:
                                _thumb = None
                    # Audit B4: title/desc/tags khaali hon toh
                    # growth_pack se system khud bhare.
                    _title = str(post.get("title") or "")
                    if _title.strip() == "Test reel — asal MP4 saboot":
                        _title = ""  # placeholder poster tak kabhi nahi
                    _desc = str(post.get("description") or "")
                    _tags = _yt_tags_from_caption(_cap)
                    if not _title.strip() or not _desc.strip() or not _tags:
                        try:
                            import growth_pack as _gp
                            _pack = _gp.youtube_pack(
                                channel,
                                str(post.get("topic") or _title
                                    or "video")[:200],
                                (_title or _cap or "video")[:200])
                            if not _desc.strip():
                                _desc = _pack["description"]
                            if not _tags:
                                _tags = _pack["tags"]
                            if not _title.strip() and _pack["titles"]:
                                _title = _pack["titles"][0]
                        except Exception as _gp_e:
                            # Teesri trial: pack fail wajah gayab
                            # thi, poster sirf "title khaali" bolta
                            # tha. Asal wajah entry mein rakho.
                            entry["metadata_pack_error"] = (
                                f"{type(_gp_e).__name__}: "
                                f"{_gp_e}")[:300]
                    entry["youtube"] = _call_poster(yt,
                        channel, _title, _desc, _tags,
                        video_url=media_url or None, video_path=yt_path,
                        privacy=_yt_privacy, thumbnail_path=_thumb,
                        today=today, state=state, item=post)
                except Exception as e:
                    entry["youtube"] = {"status": "blocked",
                                        "error": _redact(e)}
        caption = post.get("caption") or post.get("title") or ""
        if not isinstance(caption, str):
            caption = str(caption)
        ig_route = os.environ.get("IG_UPLOAD_ROUTE", "video_url").strip().lower()
        if "instagram" in entry or "instagram" not in plats:
            pass
        elif not _recheck("instagram"):
            pass
        elif _is_photo:
            # Cycle59: photo -> ig_post_photo (gate band = dry-run,
            # network zero; publish_decision/ledger/_recheck upar
            # wahi suraksha se guzra hai).
            ig = poster.get("ig_photo") or posting.ig_post_photo
            if not callable(ig):
                entry["instagram"] = {"status": "blocked",
                                      "pre_poster_blocked": True,
                                      "error": "ig_photo poster "
                                               "callable nahi"}
            elif allowed and not media_url.startswith("https://"):
                entry["instagram"] = {
                    "status": "blocked", "pre_poster_blocked": True,
                    "error": "photo_post ko public https image_url "
                             "chahiye — media_url https nahi, "
                             "post nahi hua"}
            else:
                try:
                    entry["instagram"] = _call_poster(
                        ig, channel,
                        media_url or "https://example.invalid/photo.jpg",
                        caption, today=today, state=state, item=post)
                except Exception as e:
                    entry["instagram"] = {"status": "blocked",
                                          "error": _redact(e)}
        elif allowed and ig_route == "resumable" and path:
            ig = poster.get("ig_resumable") or posting.ig_post_reel_resumable
            if not callable(ig):
                entry["instagram"] = {"status": "blocked",
                                      "pre_poster_blocked": True,
                                      "error": "ig_resumable poster callable nahi"}
            else:
                try:
                    entry["instagram"] = _call_poster(ig, channel, path,
                                                     caption, today=today,
                                                     state=state, item=post)
                except Exception as e:
                    entry["instagram"] = {"status": "blocked",
                                          "error": _redact(e)}
        elif allowed and not media_url.startswith("https://") and path:
            host = poster.get("host")
            hosted = None
            try:
                if host:
                    if not callable(host):
                        raise TypeError("host poster callable nahi")
                    hosted = host(path)
                else:
                    from media_host import litterbox_upload
                    hosted = litterbox_upload(path, retention="72h")
                if not isinstance(hosted, dict) or \
                        not str(hosted.get("url") or "").startswith("https://"):
                    raise ValueError("host return dict https url nahi")
                media_url = hosted["url"]
                entry["instagram_host"] = {
                    "route": hosted.get("route", "litterbox"),
                    "retention": hosted.get("retention", "72h"),
                    "note": "temp link — publish FINISHED ke baad kaam "
                            "khatm, link khud udega"}
            except Exception as e:
                entry["instagram"] = {
                    "status": "blocked", "pre_poster_blocked": True,
                    "error": "temp host (Litterbox) fail: "
                             + _redact(e) + " — IG post "
                             "nahi hua, YT par asar nahi"}
                media_url = ""
            if media_url:
                ig = poster.get("ig") or posting.ig_post_reel
                if not callable(ig):
                    entry["instagram"] = {"status": "blocked",
                                          "pre_poster_blocked": True,
                                          "error": "ig poster callable nahi"}
                else:
                    try:
                        entry["instagram"] = _call_poster(ig, channel, media_url,
                                                         caption, today=today,
                                                         state=state, item=post)
                    except Exception as e:
                        entry["instagram"] = {"status": "blocked",
                                              "error": _redact(e)}
        elif allowed and "instagram" in plats and \
                not media_url.startswith("https://") and not path:
            entry["instagram"] = {"status": "blocked",
                                  "pre_poster_blocked": True,
                                  "error": "Instagram ko public https "
                                           "video_url ya local file "
                                           "(temp host ke liye) chahiye — "
                                           "dono nahi, post nahi hua"}
        elif "instagram" in plats:
            ig = poster.get("ig") or posting.ig_post_reel
            if not callable(ig):
                entry["instagram"] = {"status": "blocked",
                                      "pre_poster_blocked": True,
                                      "error": "ig poster callable nahi"}
            else:
                try:
                    entry["instagram"] = _call_poster(ig,
                        channel, media_url or "https://example.invalid/reel.mp4",
                        caption, today=today, state=state, item=post)
                except Exception as e:
                    entry["instagram"] = {"status": "blocked",
                                          "error": _redact(e)}
        if allowed:
            for platform in _effective_plats:
                res = entry.get(platform)
                if isinstance(res, dict) and (
                        res.get("persist_blocked")
                        or str(res.get("status", ""))
                        .startswith("already-")) \
                        and platform not in _pre_internal_plats:
                    # Cycle73: poster ne internal marker lautaya —
                    # asal publish saboot nahi. Blocked (marker
                    # bina, taaki counting attempted/partial sach
                    # bole) + ledger attempting->failed, agli run
                    # retry. Genuine pre-poster marker neeche
                    # continue hoga, duplicate-rok barkarar.
                    entry[platform] = {
                        "status": "blocked",
                        "error": "poster ne internal marker "
                                 "(already-*/persist_blocked) "
                                 "lautaya — publish saboot nahi"}
                    _led = _ledger_entry(state, _pid, platform)
                    if _led and _led.get("status") == "attempting":
                        _led["status"] = "failed"
                        _led["error"] = "poster internal marker"
                    continue
                if isinstance(res, dict) and res.get("persist_blocked"):
                    continue  # attempting barkarar, duplicate rok
                if isinstance(res, dict) and str(
                        res.get("status", "")).startswith("already-"):
                    # Cycle61 apply (16 Dec): already-posted/
                    # already-attempting duplicate-rok entry hai,
                    # poster result nahi. Final loop use overwrite
                    # karke blocked + ledger attempting->failed kar
                    # deta tha — crash ke baad publish ho chuka post
                    # dobara post ho sakta tha. Entry + ledger dono
                    # untouched; already-posted count mein success
                    # (_is_success), already-attempting success nahi.
                    continue
                if isinstance(res, dict):
                    if _is_success(res) and not str(res.get("status", "")).startswith("already-"):
                        if not _save_publish_result(state, post, platform, res):
                            # Nakli/adhura publish result: POSTED kabhi
                            # nahi, entry blocked + attempting failed.
                            entry[platform] = {
                                "status": "blocked",
                                "error": "poster result asal publish "
                                         "saboot nahi (url/media_id "
                                         "jaanch fail)"}
                            _led = _ledger_entry(state, _pid, platform)
                            if _led and _led.get("status") == "attempting":
                                _led["status"] = "failed"
                                _led["error"] = "invalid publish result"
                    else:
                        if not (res.get("error") or res.get("status") == "blocked"):
                            entry[platform] = {
                                "status": "blocked",
                                "error": "poster returned invalid result"
                            }
                        _led = _ledger_entry(state, _pid, platform)
                        if _led and _led.get("status") == "attempting":
                            _led["status"] = "failed"
                            _led["error"] = _redact(res.get("error") or "invalid result")[:200]
                else:
                    # Cycle71 apply (16 Dec): poster None lautaye toh
                    # pehle koi branch nahi chalti thi (dict nahi,
                    # elif res is not None bhi nahi) — ledger
                    # attempting atka, agli har run already-attempting
                    # rok, poster zero, post kabhi POSTED nahi.
                    # Non-dict/exception/error par failed+retry pehle
                    # se hai; None bhi wahi policy (nayi duplicate
                    # risk nahi, missing branch poori hui).
                    _reason = "poster return None" if res is None \
                        else "poster return non-dict"
                    _led = _ledger_entry(state, _pid, platform)
                    if _led and _led.get("status") == "attempting":
                        _led["status"] = "failed"
                        _led["error"] = _reason
                    entry[platform] = {"status": "blocked",
                                       "error": _reason}
            # Cycle70 apply (16 Dec): _save_publish_result pehle
            # platform success par hi post POSTED kar deta tha —
            # dusra platform fail ho toh entry partial par post
            # POSTED, agli run sirf APPROVED dekhti hai, failed
            # platform kabhi retry nahi hota tha. Saare effective
            # platform success (posted/already-posted) na hon toh
            # post APPROVED hi rahe; succeeded platform already-
            # posted duplicate-rok se dobara nahi chalega, failed
            # retry hoga. already-attempting success nahi gina —
            # uska duplicate-rok ledger mein hai, post status se
            # nahi, isliye APPROVED rehne se rok nahi khulti.
            if _effective_plats and not all(
                    _is_success(entry.get(p)) for p in _effective_plats):
                if post.get("status") == "POSTED":
                    post["status"] = "APPROVED"
            elif _effective_plats:
                # Cycle72 apply (16 Dec): saare effective platform
                # already-posted hon toh entry "posted", poster zero
                # (duplicate rok sahi) — par post APPROVED atka
                # rehta tha, kyunki POSTED sirf _save_publish_result
                # (genuine poster success) karta hai aur already-*
                # final loop mein continue hota hai. Har run re-plan,
                # post queue se kabhi bahar nahi. Saare success par
                # POSTED pakka karo; nakli-url wala _save-reject
                # entry blocked ho chuki hoti hai, isliye woh yahan
                # success gin hi nahi sakta. already-attempting
                # success nahi — woh upar wali branch mein APPROVED
                # rakhta hai, duplicate-rok barkarar.
                post["status"] = "POSTED"
                if not post.get("posted_url"):
                    for _p in _effective_plats:
                        _u = (entry.get(_p) or {}).get("posted_url") \
                            or (entry.get(_p) or {}).get("url")
                        if isinstance(_u, str) and _u.strip():
                            post["posted_url"] = _u.strip()
                            break
            if callable(persist):
                try:
                    persist(state)
                except Exception as _pe:
                    # Cycle68 apply (16 Dec): final persist ek baar
                    # retry (upsert idempotent, poster dobara nahi
                    # chalta). Phir bhi fail + attempting bana tha
                    # toh ledger resolution (posted/failed) save
                    # nahi hua — persisted state attempting par
                    # atka rahega, isliye saaf "posted"/"attempted"
                    # jhooth hai; neeche status par
                    # _persist_failed suffix lagega. Attempting
                    # duplicate-rok barkarar hai, poster dobara
                    # chalane ka sanket bilkul nahi.
                    try:
                        persist(state)
                    except Exception as _pe2:
                        entry["persist_error"] = _redact(_pe2)
                        # Sirf tab jab attempting persist safal hua
                        # tha — attempting-persist hi fail ho toh
                        # persisted state mein attempting hai hi
                        # nahi, poster zero, status blocked sach hai
                        # (Cycle63).
                        if _attempting_persisted:
                            entry["final_persist_failed"] = True
            if yt_tmp:
                try:
                    os.unlink(yt_tmp)
                except OSError:
                    pass  # C49:CLEANUP
        _platform_results = [entry.get(p) for p in _effective_plats]
        if not allowed:
            entry["status"] = "dry-run"
        elif not _effective_plats:
            # Cycle62 apply (16 Dec): photo_post destinations sirf
            # ["youtube"] -> effective khaali, koi poster chala hi
            # nahi. Counting block 0/0 par "attempted" jhooth bolta
            # tha; asal haal blocked hai (youtube entry blocked).
            entry["status"] = "blocked"
        elif all(isinstance(entry.get(p), dict)
                 and (entry[p].get("persist_blocked")
                      or entry[p].get("publish_blocked")
                      or entry[p].get("recheck_blocked")
                      or entry[p].get("pre_poster_blocked"))
                 for p in _effective_plats):
            # Cycle63 apply (16 Dec): attempting-persist fail par
            # har platform persist_blocked, poster ZERO chala
            # (duplicate-rok). Counting use failed gin kar overall
            # "attempted" jhooth bolta tha; asal haal blocked hai.
            # Mixed (already-posted + persist_blocked) purana
            # partial/posted counting hi rakhta hai.
            # Cycle64 apply (16 Dec): publish_decision har platform
            # rok de toh bhi poster ZERO, ledger khaali, phir bhi
            # "attempted" banta tha. publish_blocked marker se wahi
            # blocked; mixed already-posted+publish_blocked partial
            # barkarar, genuine poster fail attempted barkarar.
            # Cycle65 apply (16 Dec): per-delivery _recheck fail
            # (approval ke baad file badli) par bhi poster ZERO,
            # recheck_blocked marker se wahi blocked; genuine
            # poster raise/blocked attempted hi rahega.
            # Cycle66 apply (16 Dec): pre-poster blocked (photo
            # https url nahi / temp host fail / poster callable
            # nahi / download fail) par bhi poster ZERO chala;
            # pre_poster_blocked marker se wahi blocked. Genuine
            # poster raise/blocked-return attempted barkarar.
            entry["status"] = "blocked"
        else:
            _n_posted = 0
            _n_failed = 0
            for r in _platform_results:
                if _is_success(r):
                    _n_posted += 1
                else:
                    _n_failed += 1
            if _n_failed == 0 and _n_posted > 0:
                entry["status"] = "posted"
            elif _n_posted > 0:
                entry["status"] = "partial"
            else:
                entry["status"] = "attempted"
        if entry.get("final_persist_failed"):
            # Cycle68: asal haal status mein dikhe, saaf posted/
            # attempted/blocked nahi (ledger resolution save nahi).
            entry["status"] = str(entry.get("status")) \
                + "_persist_failed"
        plans.append(entry)
    return plans


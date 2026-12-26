"""Caption timing asal awaaz se — Edge TTS WordBoundary (27 Dec 2026).

Jad: reel_factory.word_timings() shabd-lambai weight se samay baantta
tha (andaza), isliye caption awaaz se mismatch hota tha. Edge TTS
pehle se wordBoundaryEnabled=true par har shabd ka asal Offset/
Duration (100-nanosecond ticks) bhejta hai; tunnel use phenk deta
tha. Ab wahi asal timing caption chalati hai — Whisper quota zero,
kyunki awaaz humne khud banayi hai, uski timing TTS khud deta hai.

Boundary na mile (purana cache, Kokoro fallback) toh caller estimate
par jata hai aur source imaandaari se "estimate" record hota hai —
andaze ko asal kabhi nahi kaha jata.
"""
import json
import math
import os
import re

TICKS_PER_SECOND = 10_000_000  # 100ns ticks; /100 wali galti 1000x hai


def parse_boundary_payload(payload):
    """Ek audio.metadata JSON payload -> [{text,start,end}] seconds mein.

    Galat/ajnabi payload par khaali list (raise nahi) — metadata
    kharab ho toh awaaz phir bhi bache, caption estimate par jaye.
    """
    out = []
    try:
        obj = json.loads(payload) if isinstance(
            payload, (str, bytes)) else payload
        if not isinstance(obj, dict):
            return out
        for item in obj.get("Metadata") or []:
            if not isinstance(item, dict):
                continue
            if item.get("Type") != "WordBoundary":
                continue
            data = item.get("Data") or {}
            text_obj = data.get("text") or {}
            text = text_obj.get("Text") if isinstance(
                text_obj, dict) else None
            offset = data.get("Offset")
            duration = data.get("Duration")
            if not isinstance(text, str) or not text.strip():
                continue
            if isinstance(offset, bool) or isinstance(duration, bool):
                continue
            try:
                start = float(offset) / TICKS_PER_SECOND
                dur = float(duration) / TICKS_PER_SECOND
            except (TypeError, ValueError):
                continue
            if not (math.isfinite(start) and math.isfinite(dur)):
                continue
            if start < 0 or dur <= 0:
                continue
            out.append({"text": text.strip(),
                        "start": round(start, 3),
                        "end": round(start + dur, 3)})
    except Exception:
        return []
    out.sort(key=lambda w: w["start"])
    return out


def _norm(word):
    return re.sub(r"[^\w\u0900-\u097f]", "", str(word or "")).lower()


def align_to_line(line, boundaries, trim_offset=0.0,
                  voice_duration=None):
    """Boundary timings ko caption line ke shabdon par lagao.

    Spoken roop pronunciation wala ho sakta hai, isliye pehle ginati
    milao: ginati barabar ho toh index se lagao (shabd line ke hi
    dikhenge, samay asal). Ginati alag ho toh asal samay-window ko
    line shabdon mein unke asal boundary-span ke anupaat se baanto —
    phir bhi window asal hai, sirf andar ka bantwara andaza hai, aur
    source mein woh saaf likha jata hai.

    Returns (timings, source) ya (None, wajah).
    """
    words = str(line or "").split()
    if not words or not boundaries:
        return None, "boundary khaali"
    try:
        trim = float(trim_offset)
    except (TypeError, ValueError):
        return None, "trim offset galat"
    if not math.isfinite(trim) or trim < 0:
        return None, "trim offset galat"
    adj = []
    for b in boundaries:
        s = max(0.0, float(b["start"]) - trim)
        e = max(s + 0.01, float(b["end"]) - trim)
        adj.append({"text": b.get("text", ""), "start": s, "end": e})
    if voice_duration:
        vd = float(voice_duration)
        # Boundary window awaaz se 20%+ bada ho toh timing kisi aur
        # audio ki hai — squeeze karne se behtar estimate fallback.
        if (math.isfinite(vd) and vd > 0 and adj
                and adj[-1]["end"] > vd * 1.2 + 0.25):
            return None, "boundary window awaaz se bahut bada"
        if math.isfinite(vd) and vd > 0:
            for a in adj:
                a["start"] = min(a["start"], max(0.0, vd - 0.01))
                a["end"] = min(max(a["end"], a["start"] + 0.01), vd)
    # Samay kabhi ulta na jaye (metadata gadbad par bhi).
    for i in range(1, len(adj)):
        if adj[i]["start"] < adj[i - 1]["start"]:
            adj[i]["start"] = adj[i - 1]["start"]
        if adj[i]["end"] <= adj[i]["start"]:
            adj[i]["end"] = adj[i]["start"] + 0.01
    if len(adj) == len(words):
        return ([{"word": w, "start": round(a["start"], 3),
                  "end": round(a["end"], 3)}
                 for w, a in zip(words, adj)],
                "edge-word-boundary")
    # Ginati alag: asal window [pehla start, aakhiri end] ko line
    # shabdon mein boundary ke kul span ke hisaab se baanto.
    win_start, win_end = adj[0]["start"], adj[-1]["end"]
    if win_end <= win_start:
        return None, "boundary window ulta"
    weights = [max(1, len(_norm(w))) for w in words]
    total = sum(weights)
    out, acc = [], 0
    for w, wt in zip(words, weights):
        s = win_start + (win_end - win_start) * acc / total
        acc += wt
        e = win_start + (win_end - win_start) * acc / total
        out.append({"word": w, "start": round(s, 3),
                    "end": round(max(e, s + 0.01), 3)})
    return out, "edge-window-estimate-split"


def load_sidecar(mp3_path):
    """<mp3>.words.json padho; na mile/gadbad ho toh []."""
    try:
        path = str(mp3_path) + ".words.json"
        if os.path.islink(path) or not os.path.isfile(path):
            return []
        if os.path.getsize(path) > 512 * 1024:
            return []
        with open(path, encoding="utf-8") as f:
            obj = json.load(f)
        words = obj.get("words") if isinstance(obj, dict) else None
        if not isinstance(words, list):
            return []
        clean = []
        for w in words[:200]:
            if not isinstance(w, dict):
                continue
            try:
                s, e = float(w["start"]), float(w["end"])
            except (KeyError, TypeError, ValueError):
                continue
            if math.isfinite(s) and math.isfinite(e) and 0 <= s < e:
                clean.append({"text": str(w.get("text", ""))[:80],
                              "start": s, "end": e})
        return clean
    except Exception:
        return []

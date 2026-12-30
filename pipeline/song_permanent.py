"""Permanent song ilaaj (28 Dec 2026, Rishabh aadesh: hit-trial band).

Jad: whole-song best-of-N ek conjunctive gate par all-or-nothing
redraw hai — 8 line ek saath sahi aana p^8 hai, near-miss
(33/39, ek line gayab) ki 7 sahi linein phenk di jati thi, agla
batch sirf seed badal kar wahi jua dohrata tha.

Permanent architecture, teen seedhi:
1. ACE whole-song best-of (jaisa hai) — gaya gaana pehle.
2. Near-miss par ACE REPAINT (29 Dec 2026, Rishabh aadesh:
   kaat-ke-lagaya pata lagega, ye nahi chahiye): stitch bilkul
   band. Wahi acestep-v15-turbo model task_type="repaint" mein
   poora asal gaana sun kar sirf gayab line wala hissa andar se
   dobara gaata hai — sur, awaaz, taal aur dono kinaron ka
   transition model khud banata hai, ffmpeg kaat-jod kahin nahi.
   Poora gaana phir wahi ASR gate se guzarta hai. Bounded:
   ek repaint push/run, best-of-3 seed ek hi push mein.
3. DETERMINISTIC FALLBACK: ACE phir bhi atke toh local music
   bed + Edge-TTS vocal (melody pitch contour) — shabd
   construction se pakke, gaana Approval mein bajega. Ye
   "shayari-song (deterministic)" hai, gaya gaana bolkar nahi
   becha jayega; provenance job par saaf record hoti hai.

Kasauti kahin dheeli nahi: repair ke baad wahi VOCAL_OK +
ALIGNED gate; fallback ka label imaandaar, Final OK owner ka.
"""
import base64
import hashlib
import json
import os
import subprocess

REPAIR_MIN_SCORE = 0.75
FALLBACK_ROUTE = "deterministic-shayari-song"


def deterministic_vocal_proof(report):
    """Ek hi kasauti har gate ke liye (30 Dec jad-fix).

    Run #92 mein deterministic fallback render gate paar kar gaya
    par package/derivative gate sirf VOCAL_OK maangte rahe —
    gaana bana, upload hua, Approval nahi aaya. Ab poora saboot
    ho toh har gate maane: status, route, 64-hex audio sha,
    lyric score 1.0, missing khaali, extra pass. Aadha saboot
    fail-closed. VOCAL_OK ka jhootha daava kahin nahi — label
    imaandaar DETERMINISTIC_FALLBACK hi rehta hai."""
    if not isinstance(report, dict):
        return False
    if report.get("status") != "DETERMINISTIC_FALLBACK":
        return False
    if report.get("route") != FALLBACK_ROUTE:
        return False
    sha = str(report.get("audio_sha256") or "").strip().lower()
    sha = sha.removeprefix("sha256-")
    if len(sha) != 64 or any(c not in "0123456789abcdef"
                             for c in sha):
        return False
    lm = report.get("lyric_match")
    if not isinstance(lm, dict):
        return False
    return (lm.get("score") == 1.0
            and lm.get("missing_lines") == []
            and lm.get("extra_gate_pass") is True)


def vocal_report_accepted(report):
    """VOCAL_OK ya poora deterministic saboot — dono mein se ek."""
    return (isinstance(report, dict)
            and (report.get("status") == "VOCAL_OK"
                 or deterministic_vocal_proof(report)))

# 29 Dec (Rishabh dikkat): 6 line / 36 shabd cap SIRF auto weekly
# short song ke liye hai (chhota gaana ACE saaf gaata hai). Bada/long
# ya user-diya gaana is cap se katega NAHI — uske liye section-wise
# plan hai: poora gaana ek hi ACE generation mein section headers ke
# saath jata hai, duration shabd-ginati se badhta hai, near-miss par
# repaint, gate wahi VOCAL_OK + ALIGNED, ffmpeg stitch kahin nahi.
AUTO_SHORT_MAX_LINES = 6
AUTO_SHORT_MAX_WORDS = 36
SECTION_MAX_LINES = 6
SECTION_MAX_WORDS = 36
# Safety ceiling har source par (nightly MAX_LYRICS_LINES wahi 40):
# isse bada gaana ek ACE call mein saaf nahi gayega — kaatna nahi,
# saaf blocked/error. 6/36 cap se alag hai; long gaana 40 tak poora.
MAX_SUNG_LINES = 40


def _duration_floor(sung):
    """Wahi ek formula jo generation use karta hai
    (song_factory.word_duration_floor) — plan ka duration
    asal ACE duration se alag daava na bane."""
    try:
        from song_factory import word_duration_floor
        return word_duration_floor(sung)
    except Exception:
        words = sum(len(ln.split()) for ln in sung)
        return max(30, min(300, round(
            words / 1.5 + len(sung) * 2 + 6)))


def lyrics_plan(lines, source="user"):
    """Gaane ka plan: auto short par cap, long/user par section plan.

    source="auto_weekly_short": 6 line / 36 shabd se zyada ho toh
    saaf error (chup-chaap kaatna nahi).
    source="user"/"long": koi 36-shabd cap nahi; lines ko section
    headers ([Verse]/[Chorus]...) par, warna <=6 line / <=36 shabd
    ke section mein baanta jata hai — ye sirf ACE ko structure
    samjhane ke liye hai, gaana ek hi generation mein poora banta
    hai, hisse alag bana kar jode NAHI jate.
    """
    if source not in ("auto_weekly_short", "user", "long"):
        return {"error": f"lyrics source samajh nahi aaya: "
                f"{source!r} (auto_weekly_short/user/long hi ho)"}
    raw = [str(ln).strip() for ln in (lines or [])
           if isinstance(ln, str) and ln.strip()]
    sung = [ln for ln in raw if not _is_header(ln)]
    words = sum(len(ln.split()) for ln in sung)
    if not sung:
        return {"error": "lyrics khaali hain — gaya-hua line "
                "ek bhi nahi (sirf section header gaana nahi)"}
    if len(sung) > MAX_SUNG_LINES:
        return {"error": "lyrics safety ceiling paar: "
                f"{len(sung)} line (max {MAX_SUNG_LINES}) — "
                "kaatkar chhota nahi karenge, saaf blocked"}
    if source == "auto_weekly_short":
        if len(sung) > AUTO_SHORT_MAX_LINES or words > AUTO_SHORT_MAX_WORDS:
            return {"error": "auto weekly short cap paar: "
                    f"{len(sung)} line / {words} shabd "
                    f"(max {AUTO_SHORT_MAX_LINES}/{AUTO_SHORT_MAX_WORDS})"}
        return {"kind": "auto_weekly_short", "lines": len(sung),
                "words": words, "cap_applied": True,
                "duration_seconds": _duration_floor(sung),
                "sections": [{"name": "short", "lines": len(sung),
                              "words": words}]}
    sections = []
    cur = {"name": "verse", "lines": 0, "words": 0}
    for ln in raw:
        if _is_header(ln):
            if cur["lines"]:
                sections.append(cur)
            cur = {"name": ln.strip("[]").strip().lower() or "section",
                   "lines": 0, "words": 0}
            continue
        w = len(ln.split())
        if cur["lines"] and (cur["lines"] >= SECTION_MAX_LINES
                             or cur["words"] + w > SECTION_MAX_WORDS):
            sections.append(cur)
            cur = {"name": cur["name"], "lines": 0, "words": 0}
        cur["lines"] += 1
        cur["words"] += w
    if cur["lines"]:
        sections.append(cur)
    return {"kind": "long" if len(sung) > AUTO_SHORT_MAX_LINES
            or words > AUTO_SHORT_MAX_WORDS else "user_short",
            "lines": len(sung), "words": words, "cap_applied": False,
            "duration_seconds": _duration_floor(sung),
            # Ek hi line section-seema se badi ho toh line kaati
            # nahi jayegi (user ke shabd) — par plan mein saaf
            # dikhegi, chup-chaap section-invariant toota nahi.
            "oversize_lines": [i for i, ln in enumerate(sung)
                               if len(ln.split())
                               > SECTION_MAX_WORDS],
            "sections": sections,
            "generation": "whole-song-one-ace-call",
            "stitch": False}


def _is_header(line):
    s = str(line or "").strip()
    return len(s) >= 2 and s.startswith("[") and s.endswith("]")


def sung_line_indices(lines):
    return [i for i, ln in enumerate(lines or [])
            if isinstance(ln, str) and ln.strip()
            and not _is_header(ln)]


def missing_line_indices(lines, voc):
    """Vocal report ke line_matches se gayab line ke asal index."""
    if not isinstance(voc, dict):
        return []
    report = voc.get("vocal_report") or {}
    match = report.get("lyric_match") or {}
    line_matches = match.get("line_matches") or []
    sung = sung_line_indices(lines)
    missing = []
    try:
        from song_lyric_alignment import line_is_sung
    except Exception:
        line_is_sung = None
    for pos, lm in enumerate(line_matches):
        if pos >= len(sung) or not isinstance(lm, dict):
            continue
        matched = lm.get("matched_words")
        expected = lm.get("expected_words")
        if not isinstance(matched, int) or not isinstance(expected, int):
            continue
        sung_ok = (line_is_sung(matched, expected)
                   if line_is_sung else matched * 2 >= expected)
        if not sung_ok:
            missing.append(sung[pos])
    return missing


def repaint_plan(lines, voc, alignment, duration):
    """Near-miss repaint ka plan ya None (eligible nahi).

    Eligible: score >= 0.75, sirf EK gayab line, extra gate
    pass, alignment mein padosi lineon ki timing maujood.
    Run90 (33/39=0.846, ek line gayab) iska asal case hai.
    """
    if not isinstance(voc, dict) or not isinstance(lines, list):
        return None
    report = voc.get("vocal_report") or {}
    match = report.get("lyric_match") or {}
    score = match.get("score")
    if not isinstance(score, (int, float)) or isinstance(score, bool):
        return None
    if score < REPAIR_MIN_SCORE:
        return None
    if match.get("extra_gate_pass") is False:
        return None
    missing = missing_line_indices(lines, voc)
    if len(missing) != 1:
        return None
    target = missing[0]
    if not isinstance(alignment, dict):
        return None
    alines = alignment.get("lines") or []
    if target >= len(alines):
        return None
    sung = sung_line_indices(lines)
    pos = sung.index(target) if target in sung else None
    if pos is None:
        return None
    prev_end = 0.0
    next_start = None
    if pos > 0:
        prev = alines[sung[pos - 1]] if sung[pos - 1] < len(alines) else {}
        if isinstance(prev, dict) and isinstance(
                prev.get("end"), (int, float)):
            prev_end = float(prev["end"])
        else:
            return None
    if pos + 1 < len(sung):
        nxt = alines[sung[pos + 1]] if sung[pos + 1] < len(alines) else {}
        if isinstance(nxt, dict) and isinstance(
                nxt.get("start"), (int, float)):
            next_start = float(nxt["start"])
        else:
            return None
    if next_start is None:
        if not isinstance(duration, (int, float)) or duration <= prev_end:
            return None
        next_start = float(duration)
    if next_start - prev_end < 1.0:
        return None
    # Repaint ka documented working range 3-90s hai: window
    # 3s se chhota ho toh dono taraf barabar phailao (0/duration
    # seema ke andar), warna padosi line ke kinare tak hi rakho
    # taaki sahi linein model dobara na gaaye.
    r_start, r_end = prev_end, next_start
    if r_end - r_start < 3.0:
        pad = (3.0 - (r_end - r_start)) / 2.0
        r_start = max(0.0, r_start - pad)
        r_end = r_start + 3.0
        if isinstance(duration, (int, float)) \
                and r_end > float(duration):
            r_end = float(duration)
            r_start = max(0.0, r_end - 3.0)
    return {
        "target_index": target,
        "target_pos": pos,
        "target_line": lines[target],
        "repaint_start": round(r_start, 3),
        "repaint_end": round(r_end, 3),
        "instruction": (
            "Sing this Hindi line clearly and completely in "
            "the repainted section: " + str(lines[target])
            + ". Keep the same singer, voice, melody, tempo "
              "and accompaniment as the surrounding song; "
              "seamless continuation, no mumbling, no humming."),
        "score": round(float(score), 4),
    }


# Purana naam kahin bacha ho toh wahi plan mile — stitch wala
# raasta code mein hai hi nahi.
repair_plan = repaint_plan


def _probe_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "format=duration", "-of", "json", path],
        capture_output=True, text=True, timeout=60, check=True)
    return float((json.loads(out.stdout or "{}").get("format")
                  or {}).get("duration"))


SRC_AUDIO_MAX_BYTES = 700_000


def encode_src_audio(path, out_dir):
    """Best take ko repaint ke src_audio ke roop mein Kaggle
    kernel tak bhejne layak banao: mp3 160k stereo (bada ho toh
    128k), base64 + sha256. Kaggle job JSON ki seema ke andar
    hard cap — cap paar ho toh saaf error, chup-chaap kata
    audio model ko nahi jayega.
    -> {b64, sha256, bytes, format} ya {error}."""
    if not path or not os.path.isfile(path) \
            or os.path.getsize(path) == 0:
        return {"error": "repaint src audio missing/empty hai"}
    os.makedirs(out_dir, exist_ok=True)
    out_mp3 = os.path.join(out_dir, "repaint-src.mp3")
    for bitrate in ("160k", "128k", "96k"):
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", path,
                 "-vn", "-ac", "2", "-ar", "48000",
                 "-codec:a", "libmp3lame", "-b:a", bitrate,
                 out_mp3],
                check=True, capture_output=True, timeout=300)
        except Exception as e:
            return {"error": "repaint src encode fail: "
                    f"{type(e).__name__}"}
        if os.path.isfile(out_mp3) \
                and 0 < os.path.getsize(out_mp3) \
                <= SRC_AUDIO_MAX_BYTES:
            break
    else:
        return {"error": "repaint src audio cap se bada hai "
                f"({os.path.getsize(out_mp3)} bytes > "
                f"{SRC_AUDIO_MAX_BYTES})"}
    with open(out_mp3, "rb") as fh:
        blob = fh.read()
    return {"b64": base64.b64encode(blob).decode("ascii"),
            "sha256": hashlib.sha256(blob).hexdigest(),
            "bytes": len(blob), "format": "mp3"}


# Melody contour: har line ko halka pitch kadam (semitone),
# zyada nahi — formant bigdega, awaaz chipmunk banegi.
_PITCH_CONTOUR = (0, 2, 4, 2, 0, 2, 4, 2)


def _pitch_shift_part(samples, semitones, work_dir, idx):
    """Ek vocal part ko semitone shift (duration wahi).
    Fail par asal samples wapas — fallback kabhi is par na ruke."""
    if not semitones:
        return samples
    try:
        import numpy as np
        import reel_factory as rf
        src = os.path.join(work_dir, f"fb-voice-{idx}.wav")
        dst = os.path.join(work_dir, f"fb-voice-{idx}-pitch.wav")
        pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2")
        rf._atomic_write_wav(src, 1, 2, 44100, pcm.tobytes())
        ratio = 2 ** (semitones / 12.0)
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", src, "-af",
             f"asetrate=44100*{ratio:.6f},aresample=44100,"
             f"atempo={1.0 / ratio:.6f}",
             "-ar", "44100", "-ac", "1", dst],
            check=True, capture_output=True, timeout=120)
        shifted = rf._read_wav_mono(dst)
        if shifted is None or len(shifted) < 4410:
            return samples
        return shifted.astype("float32")
    except Exception:
        return samples


def build_deterministic_fallback(lines, out_dir, job_id,
                                 seed_text=""):
    """Local bed + TTS vocal shayari-song. Shabd construction se
    pakke — ye ACE gaya gaana NAHI hai, label imaandaar hai.
    -> {file, alignment, vocal_report, route, duration}
       ya {error}."""
    sung = [ln for ln in (lines or [])
            if isinstance(ln, str) and ln.strip()
            and not _is_header(ln)]
    if not sung:
        return {"error": "fallback ke liye lyrics khaali hain"}
    try:
        import reel_factory as rf
        os.makedirs(out_dir, exist_ok=True)
        safe = "".join(c if c.isalnum() or c in "-_" else "-"
                       for c in str(job_id or "song"))[:60]
        work = os.path.join(out_dir, f"{safe}-fallback")
        os.makedirs(work, exist_ok=True)
        parts = rf.synth_voice(sung, "shayari", work)
        intro = 2.0
        pause = 0.75
        offsets = []
        cursor = intro
        shaped = []
        for i, part in enumerate(parts):
            offsets.append(round(cursor, 3))
            samples = _pitch_shift_part(
                part["samples"],
                _PITCH_CONTOUR[i % len(_PITCH_CONTOUR)], work, i)
            part = dict(part)
            part["samples"] = samples
            part["duration"] = round(len(samples) / 44100, 3)
            shaped.append(part)
            cursor += part["duration"] + pause
        total = round(cursor - pause + 3.0, 3)
        # Bed: intro + har line+pause + outro, chord har hisse par.
        bed_durs = [intro]
        for part in shaped:
            bed_durs.append(part["duration"] + pause)
        bed_durs.append(max(0.5, total - sum(bed_durs)))
        bed_wav = os.path.join(work, "bed.wav")
        rf.make_music_bed(
            "song", bed_durs, bed_wav, gain=0.32,
            seed=seed_text or safe, mood="romantic")
        out_wav = os.path.join(out_dir, f"{safe}-deterministic.wav")
        rf.mix_voice_and_bed(shaped, offsets, bed_wav, total,
                             out_wav)
        if not os.path.isfile(out_wav) \
                or os.path.getsize(out_wav) == 0:
            return {"error": "fallback audio bani nahi"}
        # Alignment construction timings se, phir wahi validator
        # jo ACE gaane par lagta hai — timing sach parkha jaye.
        words = []
        for part, offset, line in zip(shaped, offsets, sung):
            timings = part.get("word_timings") or []
            tokens = line.split()
            if len(timings) == len(tokens):
                for tok, t in zip(tokens, timings):
                    words.append({
                        "word": tok,
                        "start": round(offset + float(t["start"]), 3),
                        "end": round(offset + float(t["end"]), 3)})
            else:
                step = part["duration"] / max(1, len(tokens))
                for j, tok in enumerate(tokens):
                    words.append({
                        "word": tok,
                        "start": round(offset + j * step, 3),
                        "end": round(offset + (j + 1) * step, 3)})
        from song_lyric_alignment import align_reference_lyrics
        alignment = align_reference_lyrics(sung, words, total)
        if not isinstance(alignment, dict) \
                or alignment.get("status") != "ALIGNED":
            return {"error": "fallback alignment validator fail: "
                    + str((alignment or {}).get("problems"))[:300]}
        h = hashlib.sha256()
        with open(out_wav, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        alignment = dict(alignment)
        alignment["audio_sha256"] = h.hexdigest()
        alignment["timing_source"] = "deterministic-tts-construction"
        vocal_report = {
            "status": "DETERMINISTIC_FALLBACK",
            "route": FALLBACK_ROUTE,
            "audio_sha256": h.hexdigest(),
            "lyric_match": {
                "score": 1.0,
                "matched_words": sum(len(ln.split())
                                     for ln in sung),
                "expected_words": sum(len(ln.split())
                                      for ln in sung),
                "missing_lines": [],
                "extra_gate_pass": True,
                "evidence": "construction (TTS shabd pakke), "
                            "ASR daava nahi",
            },
            "note": "shayari-song (deterministic) — ACE gaya "
                    "gaana nahi; shabd construction se pakke",
        }
        return {"file": out_wav, "alignment": alignment,
                "vocal_report": vocal_report,
                "route": FALLBACK_ROUTE, "duration": total,
                "audio_sha256": h.hexdigest()}
    except Exception as e:
        return {"error": f"deterministic fallback fail: "
                f"{type(e).__name__}: {e}"[:400]}
